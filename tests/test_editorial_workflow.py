import asyncio

import pytest
from pydantic import ValidationError

from editorial.ai_provider import CandidateClaim, ResearchAssistResult
from editorial.workflow import EditorialWorkflowRequest, prepare_editorial_workflow


class FakeProvider:
    async def assist_research(self, request):
        assert request.topic == "A test of AI-assisted tennis storytelling"
        return ResearchAssistResult(
            suggested_angle="What the supplied evidence does and does not establish",
            concise_summary="The excerpts provide context, but all claims still need review.",
            candidate_claims=[
                CandidateClaim(
                    statement="AI-generated candidate claim must not become a script fact.",
                    source_ids=["official-report"],
                    confidence="medium",
                    verification_questions=["Can this be confirmed independently?"],
                )
            ],
            missing_information=["Independent confirmation"],
            human_review_required=True,
        )


def sample_workflow_request():
    return EditorialWorkflowRequest(
        topic="A test of AI-assisted tennis storytelling",
        pillar="the_stories",
        sources=[
            {
                "id": "official-report",
                "title": "Official tournament report",
                "publisher": "Example Tennis Tour",
                "url": "https://example.com/report",
                "excerpt": (
                    "This synthetic excerpt is only for testing the editorial workflow. "
                    "It contains no real player result, statistic, or match information."
                ),
                "source_type": "official",
            }
        ],
        editor_supplied_facts=[
            {
                "id": "editor-fact-1",
                "statement": "The editor supplied this sentence for the draft.",
                "source_ids": ["official-report"],
            }
        ],
    )


def test_workflow_uses_ai_angle_but_only_editor_supplied_facts():
    result = asyncio.run(
        prepare_editorial_workflow(sample_workflow_request(), FakeProvider())
    )

    assert result.workflow_status == "needs_human_review"
    assert result.research_claims_are_facts is False
    assert result.research.candidate_claims[0].statement.startswith("AI-generated")
    assert result.draft.angle == "What the supplied evidence does and does not establish"
    assert "The editor supplied this sentence" in result.draft.voiceover
    assert "AI-generated candidate claim" not in result.draft.voiceover
    evidence_beats = [beat for beat in result.draft.beats if beat.role == "evidence"]
    assert evidence_beats[0].fact_ids == ["editor-fact-1"]
    assert evidence_beats[0].source_ids == ["official-report"]
    assert result.draft.fact_check_status == "pending_human_fact_check"
    assert result.draft.publish_status == "not_queued"


def test_workflow_rejects_editor_facts_with_unknown_source_ids():
    payload = sample_workflow_request().model_dump()
    payload["editor_supplied_facts"][0]["source_ids"] = ["not-in-the-evidence-pack"]

    with pytest.raises(ValidationError, match="unknown source IDs"):
        EditorialWorkflowRequest.model_validate(payload)


def test_ai_status_reports_configuration_without_provider_instance():
    from app.main import editorial_ai_status

    status = asyncio.run(editorial_ai_status())

    assert status["provider"] == "google_gemini"
    assert status["model"]
    assert "api_key_configured" in status
