#!/usr/bin/env python3
"""Discover official ATP/WTA stories, prepare excerpts and request Gemini research notes."""
from __future__ import annotations

import argparse
import asyncio
import json
import time
from itertools import zip_longest
from dataclasses import asdict
from pathlib import Path

import httpx

from app.settings import settings
from editorial.ai_provider import (
    AIProviderError,
    GeminiFreeProvider,
    ResearchAssistRequest,
    ResearchSourceInput,
)
from editorial.news_discovery import discover_official_tennis_news
from editorial.news_research import fetch_official_article_excerpt
from editorial.topic_triage import rank_and_deduplicate, score_research_item
from editorial.topic_selection import build_editorial_shortlist


async def build_research_report(
    max_leads: int,
    *,
    selection_limit: int = 5,
    history: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    if not settings.ai_enabled:
        raise RuntimeError("AI is disabled. Set AI_ENABLED=true for this internal research run.")
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    discovered = discover_official_tennis_news(limit_per_provider=max_leads)
    atp_leads = [lead for lead in discovered if lead.publisher == "ATP Tour"]
    wta_leads = [lead for lead in discovered if lead.publisher == "WTA"]
    # Interleave publishers so ATP's longer listing cannot crowd WTA out.
    leads = [
        lead
        for pair in zip_longest(atp_leads, wta_leads)
        for lead in pair
        if lead is not None
    ][:max_leads]
    provider = GeminiFreeProvider(
        api_key=settings.gemini_api_key,
        model=settings.gemini_model,
        timeout_seconds=settings.gemini_request_timeout_seconds,
    )
    items: list[dict[str, object]] = []

    with httpx.Client(
        timeout=20.0,
        follow_redirects=True,
        headers={
            "User-Agent": "BetterCourtSide-NewsResearch/0.1 (+metadata-only)",
            "Accept": "text/html,application/xhtml+xml",
        },
    ) as client:
        for index, lead in enumerate(leads[:max_leads]):
            item: dict[str, object] = {"lead": asdict(lead)}
            try:
                excerpt = fetch_official_article_excerpt(lead, client=client)
                request = ResearchAssistRequest(
                    topic=lead.title,
                    sources=[
                        ResearchSourceInput(
                            id=lead.id,
                            title=lead.title,
                            publisher=lead.publisher,
                            url=lead.url,
                            excerpt=excerpt,
                        )
                    ],
                )
                research = await provider.assist_research(request)
                item.update(
                    {
                        "evidence_excerpt": excerpt,
                        "research": research.model_dump(mode="json"),
                        "model": provider.last_model or settings.gemini_model,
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
            # Avoid burst-fetching the tour sites and avoid burst-calling Gemini.
            if index < min(len(leads), max_leads) - 1:
                await asyncio.sleep(0.5)

    ranked_topics = rank_and_deduplicate(items)
    triage_by_id = {
        str((topic.get("lead") or {}).get("id")): topic["triage"]
        for topic in ranked_topics
    }
    for item in items:
        lead_id = str((item.get("lead") or {}).get("id"))
        item["triage"] = triage_by_id.get(lead_id) or score_research_item(item)

    shortlist = build_editorial_shortlist(
        ranked_topics,
        limit=selection_limit,
        history=history,
    )

    return {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "workflow": "official_news_discovery_to_gemini_research_triage_and_selection",
        "items": items,
        "ranked_topics": ranked_topics,
        "editorial_shortlist": shortlist,
        "triage_summary": {
            "discovered_items": len(items),
            "unique_story_clusters": len(ranked_topics),
            "duplicate_items_grouped": len(items) - len(ranked_topics),
            "high_priority": sum(topic["triage"]["priority"] == "high" for topic in ranked_topics),
            "medium_priority": sum(topic["triage"]["priority"] == "medium" for topic in ranked_topics),
            "low_priority": sum(topic["triage"]["priority"] == "low" for topic in ranked_topics),
            "top_topics": [
                {
                    "title": (topic.get("lead") or {}).get("title"),
                    "publisher": (topic.get("lead") or {}).get("publisher"),
                    "score": topic["triage"]["score"],
                    "priority": topic["triage"]["priority"],
                    "duplicate_count": topic["duplicate_count"],
                }
                for topic in ranked_topics[:5]
            ],
        },
        "publishing_enabled": settings.publishing_enabled,
        "human_review_required": True,
        "claims_are_verified_facts": False,
        "note": (
            "Research suggestions only. Verify each claim independently and add "
            "editor-approved facts before generating a script. No draft is queued or published."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-leads", type=int, default=10)
    parser.add_argument("--selection-limit", type=int, default=5)
    parser.add_argument(
        "--api-history",
        action="store_true",
        help="Load previously selected/published topics from the authenticated BCS API.",
    )
    parser.add_argument(
        "--history",
        type=Path,
        default=None,
        help="Optional JSON array of previously used topics, each with title and/or url.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(".cache/tennis-news-research.json"),
    )
    args = parser.parse_args()
    if not 1 <= args.max_leads <= 20:
        parser.error("--max-leads must be between 1 and 20")
    if not 1 <= args.selection_limit <= 20:
        parser.error("--selection-limit must be between 1 and 20")

    history: list[dict[str, object]] = []
    if args.history is not None:
        try:
            loaded = json.loads(args.history.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            parser.error(f"Cannot read --history JSON: {exc}")
        if not isinstance(loaded, list) or any(not isinstance(row, dict) for row in loaded):
            parser.error("--history must contain a JSON array of objects.")
        history = loaded

    if args.api_history:
        if not settings.ai_research_admin_token:
            parser.error("--api-history requires AI_RESEARCH_ADMIN_TOKEN in the local environment.")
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
            parser.exit(2, f"Could not load editorial history from BCS API: {exc}\\n")

    try:
        report = asyncio.run(
            build_research_report(
                args.max_leads,
                selection_limit=args.selection_limit,
                history=history,
            )
        )
    except (RuntimeError, ValueError, httpx.HTTPError) as exc:
        parser.exit(2, f"Research run not started: {exc}\n")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    successful = sum(item.get("status") == "needs_human_review" for item in report["items"])
    shortlist = report["editorial_shortlist"]
    print(f"Prepared {successful}/{len(report['items'])} Gemini research packs.")
    print(f"Editorial shortlist: {shortlist['selected_count']} topics.")
    print(f"Report: {args.output}")
    print("All claims remain unverified; no draft was queued or published.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
