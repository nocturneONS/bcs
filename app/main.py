from fastapi import FastAPI
from pydantic import BaseModel, Field

from app.settings import settings

app = FastAPI(title=settings.app_name, version="0.1.0")


class DraftRequest(BaseModel):
    topic: str = Field(min_length=8, max_length=240)
    content_pillar: str = Field(
        pattern="^(the_numbers|the_stories|the_rivalries|the_court|the_inside_game)$"
    )
    target_platforms: list[str] = Field(
        default_factory=lambda: ["instagram_reels", "youtube_shorts"]
    )


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "bettercourtside"}


@app.post("/api/v1/editorial/drafts")
async def create_editorial_draft(request: DraftRequest) -> dict[str, object]:
    """Accept an editorial brief; generation and publishing integrations are not enabled yet."""
    return {
        "status": "accepted",
        "topic": request.topic,
        "content_pillar": request.content_pillar,
        "target_platforms": request.target_platforms,
        "generation_enabled": False,
        "publishing_enabled": settings.publishing_enabled,
    }
