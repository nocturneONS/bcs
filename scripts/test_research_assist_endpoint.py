"""Exercise the protected research-assist API with synthetic evidence.

Usage:
    python scripts/test_research_assist_endpoint.py

Reads the local .env through app.settings. Never prints credentials or source text.
"""
from __future__ import annotations

import sys

from fastapi.testclient import TestClient

from app.main import app
from app.settings import settings


def main() -> int:
    if not settings.ai_enabled:
        print("STOP: AI_ENABLED is false.")
        return 2
    if not settings.gemini_api_key.strip():
        print("STOP: GEMINI_API_KEY is missing.")
        return 2
    if not settings.ai_research_admin_token.strip():
        print("STOP: AI_RESEARCH_ADMIN_TOKEN is missing.")
        return 2

    payload = {
        "topic": "Synthetic test of the protected BCS research-assist endpoint",
        "sources": [
            {
                "id": "endpoint-test-source",
                "title": "Synthetic editorial test excerpt",
                "publisher": "Local BCS endpoint test",
                "url": "https://example.com/bcs-endpoint-test",
                "excerpt": (
                    "This synthetic excerpt exists only to test the protected research "
                    "endpoint. It contains no real match result, player statistic, private "
                    "information, or factual claim about professional tennis."
                ),
            }
        ],
    }

    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/editorial/research-assist",
                json=payload,
                headers={"Authorization": f"Bearer {settings.ai_research_admin_token}"},
            )
    except Exception as exc:  # noqa: BLE001 - do not expose environment details
        print(f"FAILED: endpoint test raised {type(exc).__name__}.")
        return 1

    if response.status_code != 200:
        try:
            detail = response.json().get("detail", "no response detail")
        except ValueError:
            detail = "non-JSON error response"
        print(f"FAILED: HTTP {response.status_code}: {detail}")
        return 1

    result = response.json()
    expected = {
        "editorial_status": "needs_human_review",
        "fact_check_status": "pending_human_fact_check",
        "publish_status": "not_queued",
    }
    mismatches = [key for key, value in expected.items() if result.get(key) != value]
    if mismatches or result.get("human_review_required") is not True:
        print("FAILED: response did not preserve mandatory editorial safety gates.")
        return 1

    print("SUCCESS: protected research-assist endpoint passed.")
    print(f"Model used: {result.get('model', 'unknown')}")
    print(f"Candidate claims: {len(result.get('candidate_claims', []))}")
    print(f"Editorial status: {result['editorial_status']}")
    print(f"Fact-check status: {result['fact_check_status']}")
    print(f"Publish status: {result['publish_status']}")
    print("Credentials and source text: not displayed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
