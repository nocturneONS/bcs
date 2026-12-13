"""Orchestrate AI research suggestions into a strictly source-traceable draft.

AI-generated claims remain research leads. Only facts explicitly supplied by the
editor are passed into the deterministic script builder.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, Field, model_validator

from editorial.ai_provider import (
    GeminiFreeProvider,
    ResearchAssistRequest,
    ResearchAssistResult,
    ResearchSourceInput,
)
from editorial.drafting import build_editorial_draft
from editorial.models import (
    ContentPillar,
    EditorialDraft,
    EditorialDraftRequest,
    EvidenceFact,
    EvidenceSource,
    IdeaScores,
    Platform,
    SourceType,
)


class EditorialWorkflowSource(BaseModel):
    id: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    title: str = Field(min_length=3, max_length=240)
    publisher: str = Field(min_length=2, max_length=120)
    url: AnyHttpUrl
    excerpt: str = Field(min_length=20, max_length=6000)
    source_type: SourceType = "other"
    published_at: datetime | None = None


class EditorialWorkflowRequest(BaseModel):
    """One editor-submitted evidence pack plus facts approved for draft inclusion."""

    topic: str = Field(min_length=8, max_length=240)
    pillar: ContentPillar
    angle: str | None = Field(default=None, max_length=300)
    sources: list[EditorialWorkflowSource] = Field(min_length=1, max_length=8)
    editor_supplied_facts: list[EvidenceFact] = Field(min_length=1, max_length=12)
    target_platforms: list[Platform] = Field(
        default_factory=lambda: ["instagram_reels", "youtube_shorts"], min_length=1
    )
    scores: IdeaScores | None = None

    @model_validator(mode="after")
    def validate_evidence_references(self) -> "EditorialWorkflowRequest":
        source_ids = [source.id for source in self.sources]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("Workflow source IDs must be unique.")
        fact_ids = [fact.id for fact in self.editor_supplied_facts]
        if len(fact_ids) != len(set(fact_ids)):
            raise ValueError("Editor-supplied fact IDs must be unique.")
        if len(self.target_platforms) != len(set(self.target_platforms)):
            raise ValueError("Target platforms must be unique.")
        known_sources = set(source_ids)
        for fact in self.editor_supplied_facts:
            missing = set(fact.source_ids) - known_sources
            if missing:
                raise ValueError(
                    f"Fact {fact.id!r} references unknown source IDs: {sorted(missing)}"
                )
        return self


class EditorialWorkflowResult(BaseModel):
    research: ResearchAssistResult
    draft: EditorialDraft
    workflow_status: Literal["needs_human_review"] = "needs_human_review"
    research_claims_are_facts: Literal[False] = False


async def prepare_editorial_workflow(
    request: EditorialWorkflowRequest,
    provider: GeminiFreeProvider,
) -> EditorialWorkflowResult:
    """Run AI research assistance, then draft from editor-supplied facts only."""
    research_request = ResearchAssistRequest(
        topic=request.topic,
        sources=[
            ResearchSourceInput(
                id=source.id,
                title=source.title,
                publisher=source.publisher,
                url=source.url,
                excerpt=source.excerpt,
            )
            for source in request.sources
        ],
    )
    research = await provider.assist_research(research_request)

    draft_request = EditorialDraftRequest(
        topic=request.topic,
        pillar=request.pillar,
        # The editor's explicit angle takes precedence over the AI suggestion.
        angle=request.angle or research.suggested_angle,
        sources=[
            EvidenceSource(
                id=source.id,
                title=source.title,
                publisher=source.publisher,
                url=source.url,
                source_type=source.source_type,
                published_at=source.published_at,
            )
            for source in request.sources
        ],
        # Never promote AI candidate claims into script facts.
        facts=request.editor_supplied_facts,
        target_platforms=request.target_platforms,
        scores=request.scores,
    )
    draft = build_editorial_draft(draft_request)
    return EditorialWorkflowResult(research=research, draft=draft)
