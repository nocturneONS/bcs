import asyncio
import json

import httpx
import pytest

from editorial.ai_provider import (
    AIProviderError,
    GeminiFreeProvider,
    ResearchAssistRequest,
)


def make_request() -> ResearchAssistRequest:
    return ResearchAssistRequest(
        topic="A surprising comeback at the Australian Open",
        sources=[
            {
                "id": "source-1",
                "title": "Official match report",
                "publisher": "ATP Tour",
                "url": "https://www.atptour.com/en/news/example",
                "excerpt": (
                    "The official report says the player recovered from a set down "
                    "and won the match in four sets."
                ),
            }
        ],
    )


def test_gemini_research_response_is_validated_and_source_linked():
    output = {
        "suggested_angle": "How the comeback changed the momentum",
        "concise_summary": "The supplied report describes a comeback from a set down.",
        "candidate_claims": [
            {
                "statement": "The player recovered from a set down.",
                "source_ids": ["source-1"],
                "confidence": "high",
                "verification_questions": ["Can the official match score be cross-checked?"],
            }
        ],
        "missing_information": ["Exact set scores"],
        "human_review_required": True,
    }

    def handler(request):
        assert request.headers["x-goog-api-key"] == "test-key"
        body = {
            "candidates": [
                {"content": {"parts": [{"text": json.dumps(output)}]}}
            ]
        }
        return httpx.Response(200, json=body, request=request)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = GeminiFreeProvider(api_key="test-key", client=client)
            return await provider.assist_research(make_request())

    result = asyncio.run(run())
    assert result.candidate_claims[0].source_ids == ["source-1"]
    assert result.human_review_required is True


def test_rejects_claims_that_reference_unknown_sources():
    output = {
        "suggested_angle": "An angle grounded in the supplied report",
        "concise_summary": "A sufficiently long summary of the supplied report.",
        "candidate_claims": [
            {
                "statement": "A claim with a fabricated source reference.",
                "source_ids": ["not-provided"],
                "confidence": "low",
                "verification_questions": [],
            }
        ],
        "missing_information": [],
        "human_review_required": True,
    }

    def handler(request):
        body = {"candidates": [{"content": {"parts": [{"text": json.dumps(output)}]}}]}
        return httpx.Response(200, json=body, request=request)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = GeminiFreeProvider(api_key="test-key", client=client)
            await provider.assist_research(make_request())

    with pytest.raises(AIProviderError, match="unknown source IDs"):
        asyncio.run(run())


def test_only_allowlisted_free_models_are_accepted():
    with pytest.raises(ValueError, match="free-model allowlist"):
        GeminiFreeProvider(api_key="test-key", model="gemini-pro-paid")


def test_api_key_is_required():
    with pytest.raises(ValueError, match="API key"):
        GeminiFreeProvider(api_key=" ")



def test_http_errors_report_status_without_exposing_api_key():
    def handler(request):
        return httpx.Response(
            403,
            json={
                "error": {
                    "code": 403,
                    "status": "PERMISSION_DENIED",
                    "message": "API key does not have permission",
                }
            },
            request=request,
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = GeminiFreeProvider(api_key="secret-test-key", client=client)
            await provider.assist_research(make_request())

    with pytest.raises(AIProviderError, match="HTTP 403") as exc:
        asyncio.run(run())
    assert "PERMISSION_DENIED" in str(exc.value)
    assert "secret-test-key" not in str(exc.value)



def test_retries_with_alternate_allowlisted_model_after_503():
    output = {
        "suggested_angle": "A fallback model can prepare a sourced angle",
        "concise_summary": "This response is generated after the primary model is overloaded.",
        "candidate_claims": [],
        "missing_information": ["Independent confirmation"],
        "human_review_required": True,
    }
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if len(calls) == 1:
            return httpx.Response(
                503,
                json={"error": {"status": "UNAVAILABLE", "message": "high demand"}},
                request=request,
            )
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json.dumps(output)}]}}]},
            request=request,
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = GeminiFreeProvider(
                api_key="test-key", model="gemini-3.8-flash", client=client
            )
            return await provider.assist_research(make_request())

    result = asyncio.run(run())
    assert result.human_review_required is True
    assert len(calls) == 2
    assert "gemini-3.8-flash:generateContent" in calls[0]
    assert "gemini-3.1-flash-lite:generateContent" in calls[1]



def test_retries_alternate_model_after_primary_timeout():
    output = {
        "suggested_angle": "A fallback model can prepare a sourced angle",
        "concise_summary": "This response is generated after the primary model times out.",
        "candidate_claims": [],
        "missing_information": ["Independent confirmation"],
        "human_review_required": True,
    }
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if len(calls) == 1:
            raise httpx.ReadTimeout("simulated timeout", request=request)
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json.dumps(output)}]}}]},
            request=request,
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = GeminiFreeProvider(
                api_key="test-key", model="gemini-3.8-flash",
                timeout_seconds=0.01, client=client
            )
            result = await provider.assist_research(make_request())
            return provider, result

    provider, result = asyncio.run(run())
    assert result.human_review_required is True
    assert provider.last_model == "gemini-3.1-flash-lite"
    assert len(calls) == 2



def test_accepts_fenced_json_and_enforces_human_review():
    output = {
        "suggested_angle": "A test angle grounded in the supplied source",
        "concise_summary": "A sufficiently long summary based only on the synthetic excerpt.",
        "candidate_claims": [],
        "missing_information": [],
        "human_review_required": False,
    }

    def handler(request):
        return httpx.Response(
            200,
            json={
                "candidates": [{
                    "content": {
                        "parts": [{"text": "Here is the JSON:\\n```json\\n" + json.dumps(output) + "\\n```"}]
                    }
                }]
            },
            request=request,
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = GeminiFreeProvider(api_key="test-key", client=client)
            return await provider.assist_research(make_request())

    result = asyncio.run(run())
    assert result.human_review_required is True



@pytest.mark.parametrize("missing_information", [None, "Verify the final score"])
def test_normalizes_optional_missing_information_to_list(missing_information):
    output = {
        "suggested_angle": "A test angle grounded in the supplied source",
        "concise_summary": "A sufficiently long summary based only on the synthetic excerpt.",
        "candidate_claims": None,
        "missing_information": missing_information,
        "human_review_required": False,
    }

    def handler(request):
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json.dumps(output)}]}}]},
            request=request,
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = GeminiFreeProvider(api_key="test-key", client=client)
            return await provider.assist_research(make_request())

    result = asyncio.run(run())
    assert result.candidate_claims == []
    if missing_information is None:
        assert result.missing_information == []
    else:
        assert result.missing_information == [missing_information]
    assert result.human_review_required is True
