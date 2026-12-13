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
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["generation_enabled"] is False
    assert payload["publishing_enabled"] is False
