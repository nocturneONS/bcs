#!/usr/bin/env python3
"""Discover ATP/WTA official news headlines and URLs without copying article content."""
from __future__ import annotations

import argparse
from pathlib import Path

from editorial.news_discovery import discover_official_tennis_news, leads_as_json


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit-per-provider", type=int, default=30)
    parser.add_argument("--output", type=Path, default=Path(".cache/tennis-news-leads.json"))
    args = parser.parse_args()
    if not 1 <= args.limit_per_provider <= 100:
        parser.error("--limit-per-provider must be between 1 and 100")

    leads = discover_official_tennis_news(args.limit_per_provider)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(leads_as_json(leads) + "\n", encoding="utf-8")
    print(f"Discovered {len(leads)} official news leads.")
    print(f"Report: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
