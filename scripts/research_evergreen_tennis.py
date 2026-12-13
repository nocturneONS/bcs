#!/usr/bin/env python3
"""Build evergreen tennis research packs from Wikipedia and persist a shortlist."""
from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path

import httpx

from app.settings import settings
from editorial.ai_provider import (
    AIProviderError,
    GeminiFreeProvider,
    ResearchAssistRequest,
    ResearchSourceInput,
)
from editorial.evergreen_discovery import (
    WIKIPEDIA_LICENSE,
    WIKIPEDIA_LICENSE_URL,
    WIKIPEDIA_USER_AGENT,
    discover_evergreen_sources,
)
from editorial.topic_selection import build_editorial_shortlist
from editorial.topic_triage import rank_and_deduplicate


async def build_report(
    limit: int,
    *,
    selection_limit: int,
    history: list[dict[str, object]],
) -> dict[str, object]:
    if not settings.ai_enabled:
        raise RuntimeError("AI is disabled. Set AI_ENABLED=true for this internal research run.")
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    provider = GeminiFreeProvider(
        api_key=settings.gemini_api_key,
        model=settings.gemini_model,
        timeout_seconds=settings.gemini_request_timeout_seconds,
    )
    items: list[dict[str, object]] = []
    with httpx.Client(
        timeout=25.0,
        follow_redirects=True,
        headers={
            "User-Agent": WIKIPEDIA_USER_AGENT,
            "Accept": "application/json",
        },
    ) as client:
        resolved = discover_evergreen_sources(client, limit=limit)
        for seed, evidence in resolved:
            item: dict[str, object] = {
                "lead": {
                    "id": seed.id,
                    "publisher": "Wikipedia",
                    "title": seed.topic,
                    "url": evidence.url,
                    "published_at": None,
                },
                "research_source": {
                    "page_title": evidence.page_title,
                    "license": WIKIPEDIA_LICENSE,
                    "license_url": WIKIPEDIA_LICENSE_URL,
                    "attribution_required": True,
                    "secondary_sources_required": True,
                    "media_rights_note": (
                        "The article-text license does not grant rights to photographs, "
                        "videos, logos or other embedded media."
                    ),
                    "excerpt": evidence.extract,
                },
                "preferred_pillar": seed.pillar,
                "status": "research_pending",
            }
            try:
                request = ResearchAssistRequest(
                    topic=seed.topic,
                    sources=[
                        ResearchSourceInput(
                            id=seed.id,
                            title=evidence.page_title,
                            publisher="Wikipedia",
                            url=evidence.url,
                            excerpt=evidence.extract[:6000],
                        )
                    ],
                )
                research = await provider.assist_research(request)
                item.update(
                    {
                        "research": research.model_dump(mode="json"),
                        "status": "needs_human_review",
                        "fact_check_status": "pending_human_fact_check",
                        "research_claims_are_facts": False,
                    }
                )
            except (ValueError, httpx.HTTPError, AIProviderError) as exc:
                item.update(
                    {
                        "status": "research_unavailable",
                        "error_type": type(exc).__name__,
                        "error": str(exc)[:400],
                    }
                )
            items.append(item)

    ranked = rank_and_deduplicate(items)
    triage_by_id = {
        str((topic.get("lead") or {}).get("id")): topic["triage"]
        for topic in ranked
    }
    for item in items:
        lead_id = str((item.get("lead") or {}).get("id"))
        item["triage"] = triage_by_id.get(lead_id) or {
            "score": 0,
            "priority": "low",
            "recommended_action": "hold_for_later",
            "score_is_heuristic": True,
        }

    # Keep the curated pillar as the first choice; the selection helper validates
    # and preserves it while still generating a research-led angle and hook.
    for topic in ranked:
        seed_id = str((topic.get("lead") or {}).get("id") or "")
        seed = next((entry for entry, _ in discover_seed_index if entry.id == seed_id), None)
        if seed:
            topic["preferred_pillar"] = seed.pillar

    shortlist = build_editorial_shortlist(
        ranked,
        limit=selection_limit,
        history=history,
    )
    return {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "workflow": "evergreen_wikipedia_to_gemini_research_to_editorial_shortlist",
        "source_family": "evergreen_history_statistics_and_tennis_culture",
        "items": items,
        "ranked_topics": ranked,
        "editorial_shortlist": shortlist,
        "source_policy": {
            "wikipedia_text_license": WIKIPEDIA_LICENSE,
            "license_url": WIKIPEDIA_LICENSE_URL,
            "attribution_required": True,
            "independent_secondary_source_required": True,
            "media_reuse_granted": False,
            "commercial_rights_status": "not_assessed",
        },
        "publishing_enabled": settings.publishing_enabled,
        "human_review_required": True,
        "claims_are_verified_facts": False,
        "note": (
            "Evergreen research proposals only. Wikipedia is a starting point, not the "
            "sole authority for publishable claims. Independently verify every claim, "
            "review attribution and media rights, and obtain human approval. Nothing is queued or published."
        ),
    }


discover_seed_index = []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument("--selection-limit", type=int, default=5)
    parser.add_argument("--api-history", action="store_true")
    parser.add_argument("--output", type=Path, default=Path(".cache/evergreen-tennis-research.json"))
    args = parser.parse_args()
    if not 1 <= args.limit <= 12:
        parser.error("--limit must be between 1 and 12")
    if not 1 <= args.selection_limit <= 20:
        parser.error("--selection-limit must be between 1 and 20")

    history: list[dict[str, object]] = []
    if args.api_history:
        if not settings.ai_research_admin_token:
            parser.error("--api-history requires AI_RESEARCH_ADMIN_TOKEN.")
        try:
            response = httpx.get(
                f"{settings.editorial_api_base_url.rstrip('/')}/api/v1/editorial/topics/history",
                headers={"Authorization": f"Bearer {settings.ai_research_admin_token}"},
                timeout=20.0,
            )
            response.raise_for_status()
            api_history = response.json().get("history", [])
            if not isinstance(api_history, list):
                parser.error("Editorial API returned an invalid history payload.")
            history.extend(row for row in api_history if isinstance(row, dict))
            print(f"Loaded {len(api_history)} previously selected/published topics from BCS API.")
        except (httpx.HTTPError, ValueError) as exc:
            parser.exit(2, f"Could not load editorial history from BCS API: {exc}\n")

    try:
        # Keep the seed index local to the same curated bank used by discovery.
        from editorial.evergreen_discovery import EVERGREEN_SEEDS
        global discover_seed_index
        discover_seed_index = [(seed, None) for seed in EVERGREEN_SEEDS]
        report = asyncio.run(
            build_report(args.limit, selection_limit=args.selection_limit, history=history)
        )
    except (RuntimeError, ValueError, httpx.HTTPError) as exc:
        parser.exit(2, f"Evergreen research run not started: {exc}\n")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    successful = sum(item.get("status") == "needs_human_review" for item in report["items"])
    shortlist = report["editorial_shortlist"]
    print(f"Prepared {successful}/{len(report['items'])} evergreen research packs.")
    print(f"Editorial shortlist: {shortlist['selected_count']} topics.")
    print(f"Report: {args.output}")
    print("Claims remain unverified; attribution and media rights remain subject to review.")
    print("No draft was queued or published.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
