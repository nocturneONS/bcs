import hmac
import logging
from contextlib import asynccontextmanager
from uuid import UUID

import asyncpg

from editorial.ai_provider import (
    AIProviderError,
    GeminiFreeProvider,
    ResearchAssistRequest,
)
from editorial.drafting import build_editorial_draft
from editorial.models import EditorialDraftRequest
from editorial.workflow import EditorialWorkflowRequest, prepare_editorial_workflow
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import HTMLResponse

from editorial.history_api import EditorialDecisionRequest, EditorialShortlistIngestRequest
from editorial.history_store import (
    close_history_pool,
    list_decisions,
    list_topic_history,
    list_topics,
    record_decision,
    upsert_shortlist,
)

from app.settings import settings
from app.editorial_dashboard import EDITORIAL_DASHBOARD_HTML
from archive_connector.client import load_sync_manifest


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    await close_history_pool()


app = FastAPI(title=settings.app_name, version="0.5.0", lifespan=lifespan)


@app.get("/admin/editorial", response_class=HTMLResponse, include_in_schema=False)
async def editorial_dashboard() -> HTMLResponse:
    """Serve the same-origin, token-authenticated editorial review UI."""
    return HTMLResponse(EDITORIAL_DASHBOARD_HTML)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "bettercourtside"}


@app.get("/api/v1/archives/status")
async def predyktor_archive_status() -> dict[str, object]:
    """Return local sync metadata only; this read-only route does not fetch files."""
    manifest = load_sync_manifest(settings.predyktor_archive_cache_dir)
    if manifest is None:
        return {
            "status": "not_synced",
            "repository": settings.predyktor_archive_repo,
            "requested_ref": settings.predyktor_archive_ref,
            "file_count": 0,
            "row_count": 0,
            "commercially_eligible_rows": 0,
        }
    return {
        "status": "synced",
        "repository": manifest.repository,
        "requested_ref": manifest.requested_ref,
        "commit_sha": manifest.commit_sha,
        "synced_at": manifest.synced_at,
        "file_count": len(manifest.files),
        "row_count": sum(item.row_count for item in manifest.files),
        "missing_provider_rows": sum(item.missing_provider_rows for item in manifest.files),
        "commercially_eligible_rows": 0,
        "files": [
            {
                "path": item.path,
                "sha256": item.sha256,
                "row_count": item.row_count,
                "provider_counts": item.provider_counts,
                "tour_counts": item.tour_counts,
                "missing_provider_rows": item.missing_provider_rows,
                "invalid_date_rows": item.invalid_date_rows,
                "duplicate_match_rows": item.duplicate_match_rows,
            }
            for item in manifest.files
        ],
    }


@app.post("/api/v1/editorial/drafts")
async def create_editorial_draft(request: EditorialDraftRequest) -> dict[str, object]:
    """Build a source-traceable draft; this endpoint never publishes content."""
    draft = build_editorial_draft(request)
    return {
        **draft.model_dump(mode="json"),
        "generation_enabled": True,
        "publishing_enabled": settings.publishing_enabled,
    }


@app.get("/api/v1/editorial/ai/status")
async def editorial_ai_status() -> dict[str, object]:
    """Expose non-secret AI configuration and whether research assistance is available."""
    return {
        "enabled": settings.ai_enabled,
        "provider": "google_gemini",
        "model": settings.gemini_model,
        "api_key_configured": bool(settings.gemini_api_key),
        "mode": "free_model_allowlist_only",
        "publishing_enabled": settings.publishing_enabled,
    }


@app.post("/api/v1/editorial/research-assist")
async def editorial_research_assist(
    request: ResearchAssistRequest,
    authorization: str | None = Header(default=None),
) -> dict[str, object]:
    """Internal-only research assistance; requires an administrator bearer token."""
    expected_token = settings.ai_research_admin_token
    if not expected_token or not authorization or not hmac.compare_digest(
        authorization, f"Bearer {expected_token}"
    ):
        raise HTTPException(status_code=401, detail="Administrator authorization required.")
    if not settings.ai_enabled:
        raise HTTPException(status_code=503, detail="AI research assistance is disabled.")
    if not settings.gemini_api_key:
        raise HTTPException(status_code=503, detail="Gemini API key is not configured.")

    try:
        provider = GeminiFreeProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            timeout_seconds=settings.gemini_request_timeout_seconds,
        )
        result = await provider.assist_research(request)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AIProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return {
        **result.model_dump(mode="json"),
        "editorial_status": "needs_human_review",
        "fact_check_status": "pending_human_fact_check",
        "publish_status": "not_queued",
        "model": provider.last_model or settings.gemini_model,
    }



@app.post("/api/v1/editorial/workflow/prepare")
async def prepare_editorial_draft(
    request: EditorialWorkflowRequest,
    authorization: str | None = Header(default=None),
) -> dict[str, object]:
    """Run AI research suggestions and build a draft only from editor-supplied facts."""
    expected_token = settings.ai_research_admin_token
    if not expected_token or not authorization or not hmac.compare_digest(
        authorization, f"Bearer {expected_token}"
    ):
        raise HTTPException(status_code=401, detail="Administrator authorization required.")
    if not settings.ai_enabled:
        raise HTTPException(status_code=503, detail="AI research assistance is disabled.")
    if not settings.gemini_api_key:
        raise HTTPException(status_code=503, detail="Gemini API key is not configured.")

    try:
        provider = GeminiFreeProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            timeout_seconds=settings.gemini_request_timeout_seconds,
        )
        result = await prepare_editorial_workflow(request, provider)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AIProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return {
        **result.model_dump(mode="json"),
        "model": provider.last_model or settings.gemini_model,
        "publishing_enabled": settings.publishing_enabled,
    }



def _require_editorial_admin(authorization: str | None) -> None:
    expected_token = settings.ai_research_admin_token
    if not expected_token or not authorization or not hmac.compare_digest(
        authorization, f"Bearer {expected_token}"
    ):
        raise HTTPException(status_code=401, detail="Administrator authorization required.")


def _history_storage_unavailable(exc: Exception) -> HTTPException:
    logger.exception("Editorial history storage operation failed", exc_info=exc)
    return HTTPException(
        status_code=503,
        detail=(
            "Editorial history storage is unavailable. Check DATABASE_URL and apply "
            "database/migrations/002_editorial_topic_history.sql."
        ),
    )


@app.get("/api/v1/editorial/topics")
async def get_editorial_topics(
    authorization: str | None = Header(default=None),
    status: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, object]:
    """List persistent editorial topics; administrator access only."""
    _require_editorial_admin(authorization)
    try:
        topics = await list_topics(status=status, limit=limit)
    except (asyncpg.PostgresError, OSError) as exc:
        raise _history_storage_unavailable(exc) from exc
    return {"topics": topics, "count": len(topics)}


@app.post("/api/v1/editorial/topics/ingest")
async def ingest_editorial_shortlist(
    request: EditorialShortlistIngestRequest,
    authorization: str | None = Header(default=None),
) -> dict[str, object]:
    """Persist shortlist proposals while preserving existing editorial decisions."""
    _require_editorial_admin(authorization)
    try:
        topics = await upsert_shortlist(
            [topic.model_dump(mode="json") for topic in request.selected_topics]
        )
    except (asyncpg.PostgresError, OSError) as exc:
        raise _history_storage_unavailable(exc) from exc
    return {
        "saved_count": len(topics),
        "topics": topics,
        "editorial_status": "pending_editor_selection",
        "automatic_approval": False,
        "publish_status": "not_queued",
    }


@app.post("/api/v1/editorial/topics/{topic_id}/decisions")
async def decide_editorial_topic(
    topic_id: UUID,
    request: EditorialDecisionRequest,
    authorization: str | None = Header(default=None),
) -> dict[str, object]:
    """Record an auditable editorial decision; never triggers publication."""
    _require_editorial_admin(authorization)
    try:
        topic = await record_decision(
            topic_id,
            action=request.action,
            notes=request.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (asyncpg.PostgresError, OSError) as exc:
        raise _history_storage_unavailable(exc) from exc
    if topic is None:
        raise HTTPException(status_code=404, detail="Editorial topic not found.")
    return {
        "topic": topic,
        "decision_recorded": True,
        "publishing_triggered": False,
    }


@app.get("/api/v1/editorial/topics/{topic_id}/decisions")
async def get_editorial_topic_decisions(
    topic_id: UUID,
    authorization: str | None = Header(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, object]:
    """Return the append-only decision history for one topic."""
    _require_editorial_admin(authorization)
    try:
        decisions = await list_decisions(topic_id, limit=limit)
    except (asyncpg.PostgresError, OSError) as exc:
        raise _history_storage_unavailable(exc) from exc
    return {"decisions": decisions, "count": len(decisions)}



@app.get("/api/v1/editorial/topics/history")
async def get_editorial_topic_history(
    authorization: str | None = Header(default=None),
    limit: int = Query(default=10000, ge=1, le=20000),
) -> dict[str, object]:
    """Return previously selected/published topics for duplicate avoidance."""
    _require_editorial_admin(authorization)
    try:
        history = await list_topic_history(limit=limit)
    except (asyncpg.PostgresError, OSError) as exc:
        raise _history_storage_unavailable(exc) from exc
    return {"history": history, "count": len(history)}
