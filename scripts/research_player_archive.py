#!/usr/bin/env python3
"""Create a sourced, rights-aware archive research dossier for one player."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.settings import settings
from archive_connector.player_research import build_player_archive_research
from archive_connector.reader import load_cached_matches


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Research one player's match history from cached PREDYKTOR archives."
    )
    parser.add_argument("--player", required=True, help='Exact player name, e.g. "Matteo Berrettini".')
    parser.add_argument("--tournament", default="", help="Optional tournament name filter.")
    parser.add_argument("--years", default="", help="Optional comma-separated years, e.g. 2021,2026.")
    parser.add_argument("--cache-dir", default=settings.predyktor_archive_cache_dir)
    parser.add_argument("--registry", default="config/source_registry.json")
    parser.add_argument("--match-limit", type=int, default=30)
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    years = [int(value.strip()) for value in args.years.split(",") if value.strip()]
    matches = load_cached_matches(args.cache_dir, registry_path=args.registry)
    report = build_player_archive_research(
        matches,
        player_name=args.player,
        tournament=args.tournament or None,
        years=years or None,
        match_limit=args.match_limit,
    )
    output = Path(args.output) if args.output else (
        Path(args.cache_dir) / f"player-research-{args.player.lower().replace(' ', '-')}.json"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "status": "generated",
        "player": report["player"],
        "matches_found": report["match_count"],
        "candidate_facts": len(report["candidate_facts"]),
        "rights": report["rights"]["status"],
        "commercial_publication_allowed": report["rights"]["commercial_publication_allowed"],
        "output": str(output),
        "script_generation_allowed": report["review"]["script_generation_allowed"],
        "publishing_allowed": report["review"]["publishing_allowed"],
    }, indent=2))


if __name__ == "__main__":
    main()
