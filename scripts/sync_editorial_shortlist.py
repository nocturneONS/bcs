#!/usr/bin/env python3
"""Persist a generated editorial shortlist to the protected BCS API."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import httpx

from app.settings import settings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--report",
        type=Path,
        default=Path(".cache/evergreen-tennis-research.json"),
    )
    args = parser.parse_args()

    if not settings.ai_research_admin_token:
        parser.exit(2, "AI_RESEARCH_ADMIN_TOKEN is not configured.\n")
    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        parser.exit(2, f"Could not read research report: {exc}\n")

    shortlist = report.get("editorial_shortlist", {})
    topics = shortlist.get("selected_topics", [])
    if not isinstance(topics, list):
        parser.exit(2, "Research report has no valid editorial shortlist.\n")
    if not topics:
        print("No shortlist topics to persist.")
        return 0

    try:
        response = httpx.post(
            f"{settings.editorial_api_base_url.rstrip('/')}/api/v1/editorial/topics/ingest",
            headers={"Authorization": f"Bearer {settings.ai_research_admin_token}"},
            json={"selected_topics": topics},
            timeout=30.0,
        )
        response.raise_for_status()
        result = response.json()
    except httpx.HTTPError as exc:
        parser.exit(2, f"Editorial API sync failed: {exc}\n")

    print(f"Persisted {result.get('saved_count', 0)} editorial topic records.")
    print("Existing decisions and approval statuses are preserved on re-ingest.")
    print("No scripts were generated and nothing was published.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
