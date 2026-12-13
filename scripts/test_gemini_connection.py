"""Run one safe Gemini connectivity/schema smoke test using the local .env.

Usage:
    python scripts/test_gemini_connection.py

The script never prints credentials or sends real editorial/private data.
"""
from __future__ import annotations

import asyncio
import sys

from app.settings import settings
from editorial.ai_provider import (
    AIProviderError,
    GeminiFreeProvider,
    ResearchAssistRequest,
)


def main() -> int:
    if not settings.ai_enabled:
        print("STOP: AI_ENABLED is false. Enable it in your local .env before testing.")
        return 2
    if not settings.gemini_api_key.strip():
        print("STOP: GEMINI_API_KEY is missing from the local .env.")
        return 2
    if not settings.ai_research_admin_token.strip():
        print("STOP: AI_RESEARCH_ADMIN_TOKEN is missing from the local .env.")
        return 2

    request = ResearchAssistRequest(
        topic="Synthetic test: how an editorial assistant handles supplied evidence",
        sources=[
            {
                "id": "synthetic-source-1",
                "title": "Synthetic test excerpt",
                "publisher": "Local BCS smoke test",
                "url": "https://example.com/bcs-synthetic-test",
                "excerpt": (
                    "This is synthetic test material created only to verify the Gemini "
                    "connection and response schema. It contains no real match facts, "
                    "player information, personal data, or confidential editorial material."
                ),
            }
        ],
    )

    try:
        provider = GeminiFreeProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            timeout_seconds=settings.gemini_request_timeout_seconds,
        )
        result = asyncio.run(provider.assist_research(request))
    except (ValueError, AIProviderError) as exc:
        print(f"FAILED: {exc}")
        return 1
    except Exception as exc:  # noqa: BLE001 - safe diagnostic; never print request headers
        print(f"FAILED: unexpected {type(exc).__name__}; credentials were not displayed.")
        return 1

    print("SUCCESS: Gemini API connection and response validation passed.")
    print(f"Model used: {provider.last_model or settings.gemini_model}")
    print(f"Candidate claims: {len(result.candidate_claims)}")
    print(f"Human review required: {result.human_review_required}")
    print("Credentials: not displayed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
