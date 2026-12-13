import hmac

from editorial.ai_provider import (
    AIProviderError,
    GeminiFreeProvider,
    ResearchAssistRequest,
)
from editorial.drafting import build_editorial_draft
from editorial.models import EditorialDraftRequest
from editorial.workflow import EditorialWorkflowRequest, prepare_editorial_workflow
from fastapi import FastAPI, Header, HTTPException

from app.settings import settings
from archive_connector.client import load_sync_manifest

app = FastAPI(title=settings.app_name, version="0.4.0")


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
