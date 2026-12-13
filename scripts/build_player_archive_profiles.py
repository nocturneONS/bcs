#!/usr/bin/env python3
import argparse
import json
from pathlib import Path

from app.settings import settings
from archive_connector.analytics import build_player_profiles
from archive_connector.client import load_sync_manifest
from archive_connector.reader import load_cached_matches


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build multi-season ATP/WTA player profiles from cached PREDYKTOR CSVs."
    )
    parser.add_argument("--cache-dir", default=settings.predyktor_archive_cache_dir)
    parser.add_argument("--output", default="")
    parser.add_argument("--commercial-only", action="store_true")
    parser.add_argument("--registry", default="config/source_registry.json")
    args = parser.parse_args()

    manifest = load_sync_manifest(args.cache_dir)
    if manifest is None:
        raise SystemExit("No archive cache found. Run scripts/sync_predyktor_archives.py first.")
    matches = load_cached_matches(
        args.cache_dir,
        commercial_only=args.commercial_only,
        registry_path=args.registry,
    )
    profiles = build_player_profiles(matches)
    output = Path(args.output) if args.output else (
        Path(args.cache_dir) / "player_profiles.json"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "repository": manifest.repository,
        "source_commit_sha": manifest.commit_sha,
        "generated_from_matches": len(matches),
        "profiles_count": len(profiles),
        "commercial_only": args.commercial_only,
        "profiles": [profile.model_dump(mode="json") for profile in profiles],
    }
    output.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "status": "generated",
        "output": str(output),
        "matches": len(matches),
        "profiles": len(profiles),
        "commercial_only": args.commercial_only,
    }, indent=2))


if __name__ == "__main__":
    main()
