from editorial.drafting import build_editorial_draft
from editorial.models import EditorialDraftRequest
from fastapi import FastAPI

from app.settings import settings
from archive_connector.client import load_sync_manifest

app = FastAPI(title=settings.app_name, version="0.3.0")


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
