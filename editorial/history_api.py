"""Authenticated API contracts for editorial history and review decisions."""
from typing import Literal

from pydantic import BaseModel, Field, model_validator


EditorialDecision = Literal[
    "select",
    "reject",
    "defer",
    "approve",
    "mark_fact_checked",
    "clear_rights",
    "mark_published",
]


class EditorialShortlistIngestRequest(BaseModel):
    selected_topics: list[dict] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def validate_topics(self) -> "EditorialShortlistIngestRequest":
        for topic in self.selected_topics:
            if not isinstance(topic.get("title"), str) or len(topic["title"].strip()) < 8:
                raise ValueError("Each topic requires a title of at least 8 characters.")
            if not isinstance(topic.get("source_url"), str) or not topic["source_url"].startswith("https://"):
                raise ValueError("Each topic requires an HTTPS source_url.")
        return self


class EditorialDecisionRequest(BaseModel):
    action: EditorialDecision
    notes: str | None = Field(default=None, max_length=2000)
