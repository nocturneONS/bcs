import asyncio

from editorial.ai_provider import CandidateClaim, ResearchAssistResult
from editorial.news_discovery import NewsLead
from scripts import research_official_tennis_news as runner


def test_discovery_excerpt_and_gemini_are_connected_without_fact_promotion(monkeypatch):
    lead = NewsLead(
        id="atp-001",
        publisher="ATP Tour",
        title="A synthetic tennis news lead for testing",
        url="https://www.atptour.com/en/news/synthetic-story",
        published_at=None,
        discovered_at="2026-12-13T00:00:00+00:00",
    )

    wta_lead = NewsLead(
        id="wta-001",
        publisher="WTA",
        title="A synthetic WTA news lead for testing",
        url="https://www.wtatennis.com/news/synthetic-story",
        published_at=None,
        discovered_at="2026-12-13T00:00:00+00:00",
    )

    class FakeProvider:
        last_model = "gemini-3.8-flash"

        def __init__(self, **kwargs):
            assert kwargs["api_key"] == "test-key"

        async def assist_research(self, request):
            assert request.topic in {lead.title, wta_lead.title}
            assert request.sources[0].id in {lead.id, wta_lead.id}
            assert "synthetic excerpt" in request.sources[0].excerpt
            return ResearchAssistResult(
                suggested_angle="What this synthetic source can and cannot tell us",
                concise_summary="This is a test summary, not a real tennis report.",
                candidate_claims=[
                    CandidateClaim(
                        statement="This remains an unverified candidate claim.",
                        source_ids=[request.sources[0].id],
                        confidence="low",
                    )
                ],
                missing_information=["Independent corroboration"],
                human_review_required=True,
            )

    monkeypatch.setattr(runner.settings, "ai_enabled", True)
    monkeypatch.setattr(runner.settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(runner.settings, "gemini_model", "gemini-3.8-flash")
    monkeypatch.setattr(runner, "discover_official_tennis_news", lambda limit_per_provider: [lead, wta_lead])
    monkeypatch.setattr(
        runner,
        "fetch_official_article_excerpt",
        lambda lead, client: "This synthetic excerpt is long enough to test the research pipeline.",
    )
    monkeypatch.setattr(runner, "GeminiFreeProvider", FakeProvider)

    report = asyncio.run(runner.build_research_report(2))

    assert len(report["items"]) == 2
    assert [item["lead"]["publisher"] for item in report["items"]] == [
        "ATP Tour",
        "WTA",
    ]
    item = report["items"][0]
    assert item["status"] == "needs_human_review"
    assert item["research_claims_are_facts"] is False
    assert item["research"]["candidate_claims"][0]["statement"].startswith(
        "This remains an unverified"
    )
    assert report["claims_are_verified_facts"] is False
    assert report["human_review_required"] is True
    assert len(report["ranked_topics"]) == 2
    assert report["triage_summary"]["discovered_items"] == 2
    assert report["triage_summary"]["unique_story_clusters"] == 2
    assert all("triage" in research_item for research_item in report["items"])
    assert "editorial_shortlist" in report
    assert report["editorial_shortlist"]["automatic_approval"] is False
    assert report["editorial_shortlist"]["scripts_generated"] is False
    assert all(
        topic["editorial_status"] == "pending_editor_selection"
        for topic in report["editorial_shortlist"]["selected_topics"]
    )


def test_research_runner_refuses_when_ai_is_disabled(monkeypatch):
    monkeypatch.setattr(runner.settings, "ai_enabled", False)

    try:
        asyncio.run(runner.build_research_report(1))
    except RuntimeError as exc:
        assert "AI is disabled" in str(exc)
    else:
        raise AssertionError("Expected AI-disabled guard to stop the run")
