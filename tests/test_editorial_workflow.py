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



def test_protected_workflow_endpoint_returns_research_and_safe_draft(monkeypatch):
    import httpx

    from app import main
    from app.settings import settings

    class FakeProvider:
        last_model = "gemini-3.8-flash"

        async def assist_research(self, request):
            return ResearchAssistResult(
                suggested_angle="A suggested editorial angle from the test provider",
                concise_summary="This is a synthetic research summary for the route test.",
                candidate_claims=[
                    CandidateClaim(
                        statement="This AI claim must remain outside the factual script.",
                        source_ids=["official-report"],
                        confidence="medium",
                    )
                ],
                missing_information=[],
                human_review_required=True,
            )

    monkeypatch.setattr(settings, "ai_enabled", True)
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(settings, "ai_research_admin_token", "test-admin-token")
    monkeypatch.setattr(
        main, "GeminiFreeProvider", lambda **kwargs: FakeProvider()
    )

    async def send_request():
        transport = httpx.ASGITransport(app=main.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post(
                "/api/v1/editorial/workflow/prepare",
                json=sample_workflow_request().model_dump(mode="json"),
                headers={"Authorization": "Bearer test-admin-token"},
            )

    response = asyncio.run(send_request())
    assert response.status_code == 200
    payload = response.json()
    assert payload["model"] == "gemini-3.8-flash"
    assert payload["research"]["candidate_claims"][0]["statement"].startswith(
        "This AI claim"
    )
    assert "This AI claim" not in payload["draft"]["voiceover"]
    assert "The editor supplied this sentence" in payload["draft"]["voiceover"]
    assert payload["draft"]["publish_status"] == "not_queued"


def test_workflow_endpoint_rejects_missing_admin_token():
    import httpx

    from app import main

    async def send_request():
        transport = httpx.ASGITransport(app=main.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post(
                "/api/v1/editorial/workflow/prepare",
                json=sample_workflow_request().model_dump(mode="json"),
            )

    response = asyncio.run(send_request())
    assert response.status_code == 401
