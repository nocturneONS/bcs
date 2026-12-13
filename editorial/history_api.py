"""Authenticated API contracts for editorial history and review decisions."""
from datetime import datetime
from typing import Any, Literal

from pydantic import AnyHttpUrl, BaseModel, Field, model_validator


ContentPillar = Literal[
    "the_numbers",
    "the_stories",
    "the_rivalries",
    "the_court",
    "the_inside_game",
]
EditorialDecision = Literal[
    "select",
    "reject",
    "defer",
    "approve",
    "mark_fact_checked",
    "clear_rights",
    "mark_published",
]


class EditorialShortlistTopic(BaseModel):
    topic_id: str | None = None
    title: str = Field(min_length=8, max_length=240)
    publisher: str | None = Field(default=None, max_length=120)
    source_url: AnyHttpUrl
    published_at: datetime | None = None
    triage_score: int = Field(default=0, ge=0, le=100)
    priority: Literal["low", "medium", "high"] = "low"
    duplicate_group: str | None = None
    duplicate_count: int = Field(default=1, ge=1)
    suggested_pillar: ContentPillar | None = None
    suggested_angle: str | None = Field(default=None, max_length=300)
    suggested_hook_prompt: str | None = Field(default=None, max_length=300)
    story_direction: str | None = Field(default=None, max_length=1000)
    source_page_title: str | None = Field(default=None, max_length=240)
    source_license: str | None = Field(default=None, max_length=120)
    source_license_url: AnyHttpUrl | None = None
    attribution_required: bool = False
    secondary_sources_required: bool = True
    media_rights_note: str | None = Field(default=None, max_length=500)
    research_summary: str | None = Field(default=None, max_length=1800)
    candidate_claims: list[dict[str, Any]] = Field(default_factory=list, max_length=12)
    missing_information: list[str] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def require_https(self) -> "EditorialShortlistTopic":
        if self.source_url.scheme != "https":
            raise ValueError("Editorial source_url must use HTTPS.")
        if self.source_license_url and self.source_license_url.scheme != "https":
            raise ValueError("Source license URL must use HTTPS.")
        return self


class EditorialShortlistIngestRequest(BaseModel):
    selected_topics: list[EditorialShortlistTopic] = Field(min_length=1, max_length=20)


class EditorialDecisionRequest(BaseModel):
    action: EditorialDecision
    notes: str | None = Field(default=None, max_length=2000)
