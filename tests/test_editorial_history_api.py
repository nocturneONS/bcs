import asyncio
from uuid import uuid4

import httpx

from app import main
from app.settings import settings


def run_request(method, path, *, token=None, json=None):
    async def send():
        transport = httpx.ASGITransport(app=main.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            headers = {"Authorization": f"Bearer {token}"} if token else {}
            return await client.request(method, path, json=json, headers=headers)

    return asyncio.run(send())


def test_editorial_history_routes_require_admin_token(monkeypatch):
    monkeypatch.setattr(settings, "ai_research_admin_token", "history-admin")

    assert run_request("GET", "/api/v1/editorial/topics").status_code == 401
    assert run_request(
        "POST",
        "/api/v1/editorial/topics/ingest",
        json={"selected_topics": [{
            "title": "A sufficiently long tennis headline",
            "source_url": "https://www.atptour.com/en/news/example",
        }]},
    ).status_code == 401


def test_ingest_shortlist_persists_proposals_without_approval(monkeypatch):
    monkeypatch.setattr(settings, "ai_research_admin_token", "history-admin")
    saved = [{
        "id": "topic-1",
        "title": "A sufficiently long tennis headline",
        "editorial_status": "pending_editor_selection",
        "fact_check_status": "pending_human_fact_check",
        "rights_status": "not_assessed",
        "approval_status": "not_approved",
        "publish_status": "not_queued",
    }]

    async def fake_upsert(topics):
        assert topics[0]["suggested_pillar"] == "the_stories"
        assert topics[0]["source_license"] == "CC BY-SA 4.0"
        assert topics[0]["attribution_required"] is True
        assert topics[0]["research_summary"] == "A concise source-linked research summary."
        assert topics[0]["candidate_claims"][0]["source_ids"] == ["wiki-source"]
        return saved

    monkeypatch.setattr(main, "upsert_shortlist", fake_upsert)
    response = run_request(
        "POST",
        "/api/v1/editorial/topics/ingest",
        token="history-admin",
        json={"selected_topics": [{
            "title": "A sufficiently long tennis headline",
            "source_url": "https://en.wikipedia.org/wiki/Tennis",
            "suggested_pillar": "the_stories",
            "source_license": "CC BY-SA 4.0",
            "source_license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
            "attribution_required": True,
            "research_summary": "A concise source-linked research summary.",
            "candidate_claims": [{
                "statement": "A candidate claim that needs independent verification.",
                "source_ids": ["wiki-source"],
                "confidence": "medium",
                "verification_questions": ["Can a primary source confirm this?"],
            }],
        }]},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["saved_count"] == 1
    assert payload["automatic_approval"] is False
    assert payload["publish_status"] == "not_queued"


def test_invalid_shortlist_requires_https_source(monkeypatch):
    monkeypatch.setattr(settings, "ai_research_admin_token", "history-admin")
    response = run_request(
        "POST",
        "/api/v1/editorial/topics/ingest",
        token="history-admin",
        json={"selected_topics": [{
            "title": "A sufficiently long tennis headline",
            "source_url": "http://example.com/story",
        }]},
    )

    assert response.status_code == 422


def test_decision_route_records_action_but_never_publishes(monkeypatch):
    monkeypatch.setattr(settings, "ai_research_admin_token", "history-admin")
    topic_id = uuid4()

    async def fake_decision(received_id, *, action, notes):
        assert received_id == topic_id
        assert action == "select"
        assert notes == "Worth researching"
        return {"id": str(topic_id), "editorial_status": "selected"}

    monkeypatch.setattr(main, "record_decision", fake_decision)
    response = run_request(
        "POST",
        f"/api/v1/editorial/topics/{topic_id}/decisions",
        token="history-admin",
        json={"action": "select", "notes": "Worth researching"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["decision_recorded"] is True
    assert payload["publishing_triggered"] is False
    assert payload["topic"]["editorial_status"] == "selected"


def test_decision_history_route_returns_audit_events(monkeypatch):
    monkeypatch.setattr(settings, "ai_research_admin_token", "history-admin")
    topic_id = uuid4()

    async def fake_list(received_id, *, limit):
        assert received_id == topic_id
        assert limit == 10
        return [{"action": "select", "actor": "admin"}]

    monkeypatch.setattr(main, "list_decisions", fake_list)
    response = run_request(
        "GET",
        f"/api/v1/editorial/topics/{topic_id}/decisions?limit=10",
        token="history-admin",
    )

    assert response.status_code == 200
    assert response.json()["count"] == 1


def test_persistent_topic_history_route_is_protected_and_returns_used_topics(monkeypatch):
    monkeypatch.setattr(settings, "ai_research_admin_token", "history-admin")

    async def fake_history(*, limit):
        assert limit == 10000
        return [{"title": "Already selected story", "url": "https://atptour.com/en/news/used"}]

    monkeypatch.setattr(main, "list_topic_history", fake_history)
    response = run_request(
        "GET",
        "/api/v1/editorial/topics/history",
        token="history-admin",
    )

    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert response.json()["history"][0]["title"] == "Already selected story"
