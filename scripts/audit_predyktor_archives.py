#!/usr/bin/env python3
import argparse
import json
from collections import Counter

from app.settings import settings
from archive_connector.client import load_sync_manifest
from archive_connector.reader import load_cached_matches
from archive_connector.registry import load_source_registry, provider_policy


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit cached PREDYKTOR archive provenance and rights.")
    parser.add_argument("--cache-dir", default=settings.predyktor_archive_cache_dir)
    parser.add_argument("--registry", default="config/source_registry.json")
    args = parser.parse_args()

    manifest = load_sync_manifest(args.cache_dir)
    if manifest is None:
        raise SystemExit("No archive cache found. Run scripts/sync_predyktor_archives.py first.")
    matches = load_cached_matches(args.cache_dir, registry_path=args.registry)
    providers = Counter(match.source_provider for match in matches)
    tours = Counter(match.tour for match in matches)
    seasons = Counter(str(match.match_date.year) for match in matches)
    registry = load_source_registry(args.registry)
    summary = {
        "repository": manifest.repository,
        "commit_sha": manifest.commit_sha,
        "synced_at": manifest.synced_at,
        "archive_files": len(manifest.files),
        "indexed_matches": len(matches),
        "matches_by_tour": dict(sorted(tours.items())),
        "matches_by_season": dict(sorted(seasons.items())),
        "commercially_eligible_matches": sum(
            match.commercial_publication_allowed for match in matches
        ),
        "providers": {
            provider: {
                "rows": count,
                "policy": provider_policy(provider, registry),
            }
            for provider, count in sorted(providers.items())
        },
        "files": [item.model_dump(mode="json") for item in manifest.files],
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
