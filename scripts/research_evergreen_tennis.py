#!/usr/bin/env python3
"""Build tennis editorial research packs from five publishers and optional player archives."""
from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path

import httpx

from app.settings import settings
from editorial.ai_provider import (
    GeminiFreeProvider,
    ResearchAssistRequest,
    ResearchSourceInput,
)
from editorial.evergreen_discovery import (
    PUBLISHER_SOURCES,
    USER_AGENT,
    discover_evergreen_sources,
)
from editorial.topic_selection import build_editorial_shortlist
from editorial.topic_triage import rank_and_deduplicate


async def build_report(
    limit: int,
    *,
    selection_limit: int,
    history: list[dict[str, object]],
    player_names: list[str] | None = None,
    archive_tournament: str | None = None,
    archive_years: list[int] | None = None,
    archive_cache_dir: str | None = None,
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
    with httpx.Client(
        timeout=httpx.Timeout(20.0, connect=5.0),
        follow_redirects=True,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/html",
        },
        limits=httpx.Limits(max_connections=8, max_keepalive_connections=4),
    ) as client:
        resolved, discovery_errors = discover_evergreen_sources(client, limit=limit)

    if not resolved:
        detail = "; ".join(discovery_errors) or "No articles found in publisher feeds."
        raise RuntimeError(f"No publisher articles were resolved. {detail}")

    semaphore = asyncio.Semaphore(3)

    async def research_one(index: int, evidence) -> dict[str, object]:
        item_id = f"{evidence.id}-{index:02d}"
        item: dict[str, object] = {
            "lead": {
                "id": item_id,
                "publisher_id": evidence.id,
                "publisher": evidence.publisher,
                "title": evidence.title,
                "url": evidence.url,
                "published_at": evidence.published_at,
            },
            "evidence_excerpt": evidence.excerpt,
            "research_source": {
                "page_title": evidence.title,
                "publisher": evidence.publisher,
                "license": "Not assessed — publisher terms apply",
                "license_url": None,
                "attribution_required": True,
                "secondary_sources_required": True,
                "media_rights_note": (
                    "This bounded excerpt is for internal research only. No permission "
                    "to republish article text, photographs, video, logos or other media is implied."
                ),
                "excerpt": evidence.excerpt,
            },
            "preferred_pillar": "the_stories",
            "status": "research_pending",
        }
        if len(evidence.excerpt.strip()) < 50:
            item.update({
                "status": "research_unavailable",
                "error_type": "InsufficientSourceText",
                "error": "Publisher feed/index exposed a title and link but no usable excerpt.",
            })
            print(f"Research {index}/{len(resolved)}: insufficient excerpt — {evidence.title[:80]}", flush=True)
            return item

        try:
            request = ResearchAssistRequest(
                topic=evidence.title,
                sources=[ResearchSourceInput(
                    id=item_id,
                    title=evidence.title,
                    publisher=evidence.publisher,
                    url=evidence.url,
                    excerpt=evidence.excerpt[:5000],
                )],
            )
            async with semaphore:
                research = await provider.assist_research(request)
            item.update({
                "research": research.model_dump(mode="json"),
                "status": "needs_human_review",
                "fact_check_status": "pending_human_fact_check",
                "research_claims_are_facts": False,
            })
        except Exception as exc:
            item.update({
                "status": "research_unavailable",
                "error_type": type(exc).__name__,
                "error": str(exc)[:400],
            })
        print(
            f"Research {index}/{len(resolved)}: {evidence.publisher} — "
            f"{evidence.title[:80]} [{item['status']}]",
            flush=True,
        )
        return item

    items = await asyncio.gather(*[
        research_one(index, evidence)
        for index, evidence in enumerate(resolved, start=1)
    ])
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

    shortlist = build_editorial_shortlist(ranked, limit=selection_limit, history=history)
    player_archive_research: list[dict[str, object]] = []
    if player_names:
        from archive_connector.player_research import build_player_archive_research
        from archive_connector.reader import load_cached_matches

        cache_dir = archive_cache_dir or settings.predyktor_archive_cache_dir
        archive_matches = load_cached_matches(cache_dir)
        player_archive_research = [
            build_player_archive_research(
                archive_matches,
                player_name=name,
                tournament=archive_tournament,
                years=archive_years,
            )
            for name in player_names
        ]
    return {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "workflow": "publisher_feeds_to_gemini_research_to_editorial_shortlist",
        "source_family": "bbc_espn_guardian_usopen_wimbledon_rolandgarros",
        "items": items,
        "ranked_topics": ranked,
        "editorial_shortlist": shortlist,
        "player_archive_research": player_archive_research,
        "source_policy": {
            "publishers": [source.name for source in PUBLISHER_SOURCES],
            "article_text_license": "publisher_terms_not_assessed",
            "attribution_required": True,
            "independent_secondary_source_required": True,
            "media_reuse_granted": False,
            "commercial_rights_status": "not_assessed",
            "discovery_errors": discovery_errors,
        },
        "publishing_enabled": settings.publishing_enabled,
        "human_review_required": True,
        "claims_are_verified_facts": False,
        "note": (
            "Publisher feeds and official news indexes are used to discover stories. "
            "Short excerpts are research context only; publisher terms and media rights "
            "must be reviewed before reuse. Independently verify all claims. Nothing is queued or published."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument("--selection-limit", type=int, default=5)
    parser.add_argument("--api-history", action="store_true")
    parser.add_argument(
        "--player-name", action="append", default=[],
        help="Add an exact player name for optional PREDYKTOR archive research; may be repeated.",
    )
    parser.add_argument("--player-archive-tournament", default="")
    parser.add_argument(
        "--player-archive-years", default="",
        help="Optional comma-separated archive seasons, e.g. 2021,2026.",
    )
    parser.add_argument("--player-archive-cache-dir", default="")
    parser.add_argument(
        "--output", type=Path, default=Path(".cache/evergreen-tennis-research.json")
    )
    args = parser.parse_args()
    if not 1 <= args.limit <= 30:
        parser.error("--limit must be between 1 and 30")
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
                timeout=httpx.Timeout(75.0, connect=10.0),
            )
            response.raise_for_status()
            api_history = response.json().get("history", [])
            if not isinstance(api_history, list):
                parser.error("Editorial API returned an invalid history payload.")
            history.extend(row for row in api_history if isinstance(row, dict))
            print(
                f"Loaded {len(api_history)} previously selected/published topics from BCS API.",
                flush=True,
            )
        except (httpx.HTTPError, ValueError) as exc:
            parser.exit(2, f"Could not load editorial history from BCS API: {exc}\n")

    try:
        archive_years = [
            int(value.strip()) for value in args.player_archive_years.split(",")
            if value.strip()
        ]
        report = asyncio.run(
            build_report(
                args.limit,
                selection_limit=args.selection_limit,
                history=history,
                player_names=args.player_name,
                archive_tournament=args.player_archive_tournament or None,
                archive_years=archive_years or None,
                archive_cache_dir=args.player_archive_cache_dir or None,
            )
        )
    except (RuntimeError, ValueError, httpx.HTTPError) as exc:
        parser.exit(2, f"Publisher research run failed: {exc}\n")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    successful = sum(
        item.get("status") == "needs_human_review" for item in report["items"]
    )
    shortlist = report["editorial_shortlist"]
    print(f"Prepared {successful}/{len(report['items'])} publisher research packs.")
    print(f"Editorial shortlist: {shortlist['selected_count']} topics.")
    print(f"Report: {args.output}")
    print("Claims remain unverified; publisher terms and media rights remain subject to review.")
    if report["player_archive_research"]:
        for dossier in report["player_archive_research"]:
            print(
                f"Archive research: {dossier['player']} — {dossier['match_count']} matches; "
                f"rights={dossier['rights']['status']}."
            )
    print("No draft was queued or published.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
