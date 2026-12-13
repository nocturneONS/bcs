from editorial.drafting import build_editorial_draft
from editorial.models import EditorialDraftRequest
from fastapi import FastAPI

from app.settings import settings

app = FastAPI(title=settings.app_name, version="0.2.0")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "bettercourtside"}


@app.post("/api/v1/editorial/drafts", status_code=201)
async def create_editorial_draft(request: EditorialDraftRequest) -> dict[str, object]:
    """Build a source-traceable draft; this endpoint never publishes content."""
    draft = build_editorial_draft(request)
    return {
        **draft.model_dump(mode="json"),
        "generation_enabled": True,
        "publishing_enabled": settings.publishing_enabled,
    }
