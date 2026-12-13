from datetime import UTC, datetime
from typing import Literal

from pydantic import AliasChoices, AnyHttpUrl, BaseModel, Field, model_validator


ContentPillar = Literal[
    "the_numbers",
    "the_stories",
    "the_rivalries",
    "the_court",
    "the_inside_game",
]
Platform = Literal["instagram_reels", "youtube_shorts"]
SourceType = Literal["official", "primary", "reputable_media", "research", "other"]


class EvidenceSource(BaseModel):
    id: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    title: str = Field(min_length=3, max_length=240)
    publisher: str = Field(min_length=2, max_length=120)
    url: AnyHttpUrl
    source_type: SourceType = "other"
    published_at: datetime | None = None
    checked_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class EvidenceFact(BaseModel):
    id: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    statement: str = Field(min_length=8, max_length=1200)
    source_ids: list[str] = Field(min_length=1)
    context: str | None = Field(default=None, max_length=500)


class IdeaScores(BaseModel):
    novelty: int = Field(ge=1, le=5)
    relevance: int = Field(ge=1, le=5)
    emotion: int = Field(ge=1, le=5)
    visual_potential: int = Field(ge=1, le=5)
    production_effort: int = Field(ge=1, le=5)


class EditorialDraftRequest(BaseModel):
    topic: str = Field(min_length=8, max_length=240)
    pillar: ContentPillar = Field(
        validation_alias=AliasChoices("pillar", "content_pillar")
    )
    angle: str | None = Field(default=None, max_length=300)
    sources: list[EvidenceSource] = Field(min_length=1, max_length=20)
    facts: list[EvidenceFact] = Field(min_length=1, max_length=12)
    target_platforms: list[Platform] = Field(
        default_factory=lambda: ["instagram_reels", "youtube_shorts"], min_length=1
    )
    scores: IdeaScores | None = None

    @model_validator(mode="after")
    def validate_evidence_references(self) -> "EditorialDraftRequest":
        source_ids = [source.id for source in self.sources]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("Evidence source IDs must be unique.")

        fact_ids = [fact.id for fact in self.facts]
        if len(fact_ids) != len(set(fact_ids)):
            raise ValueError("Evidence fact IDs must be unique.")

        if len(self.target_platforms) != len(set(self.target_platforms)):
            raise ValueError("Target platforms must be unique.")

        known_sources = set(source_ids)
        for fact in self.facts:
            missing = set(fact.source_ids) - known_sources
            if missing:
                raise ValueError(
                    f"Fact {fact.id!r} references unknown source IDs: {sorted(missing)}"
                )
        return self


class ScriptBeat(BaseModel):
    order: int = Field(ge=1)
    role: Literal["hook", "evidence", "close"]
    voiceover: str = Field(min_length=1)
    on_screen_text: str = Field(min_length=1, max_length=1200)
    fact_ids: list[str] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)


class PlatformVariant(BaseModel):
    platform: Platform
    caption: str
    hashtags: list[str]


class EditorialDraft(BaseModel):
    id: str
    topic: str
    pillar: ContentPillar
    angle: str | None
    title: str
    hook: str
    voiceover: str
    beats: list[ScriptBeat]
    sources: list[EvidenceSource]
    facts: list[EvidenceFact]
    platform_variants: list[PlatformVariant]
    estimated_duration_seconds: int
    editorial_status: Literal["needs_human_review"] = "needs_human_review"
    fact_check_status: Literal["pending_human_fact_check"] = "pending_human_fact_check"
    approval_status: Literal["not_approved"] = "not_approved"
    publish_status: Literal["not_queued"] = "not_queued"
    idea_score: int | None = None
