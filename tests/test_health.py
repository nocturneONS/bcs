from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_editorial_draft_does_not_publish() -> None:
    response = client.post(
        "/api/v1/editorial/drafts",
        json={
            "topic": "An unusual statistic from the hard-court season",
            "content_pillar": "the_numbers",
            "sources": [
                {
                    "id": "official-stats",
                    "title": "Official hard-court season statistics",
                    "publisher": "Example Tennis Federation",
                    "url": "https://example.com/hard-court-stats",
                    "source_type": "official",
                }
            ],
            "facts": [
                {
                    "id": "hard-court-win-rate",
                    "statement": "Player A won 72 percent of the recorded hard-court matches.",
                    "source_ids": ["official-stats"],
                }
            ],
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["generation_enabled"] is True
    assert payload["publishing_enabled"] is False
    assert payload["editorial_status"] == "needs_human_review"
    assert payload["fact_check_status"] == "pending_human_fact_check"
    assert payload["beats"][1]["source_ids"] == ["official-stats"]
