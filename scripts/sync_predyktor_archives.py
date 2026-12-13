#!/usr/bin/env python3
import argparse
import json
from pathlib import Path

from app.settings import settings
from archive_connector.client import sync_predyktor_archives


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Sync read-only annual CSV archives from the public PREDYKTOR repository."
    )
    parser.add_argument("--repository", default=settings.predyktor_archive_repo)
    parser.add_argument("--ref", default=settings.predyktor_archive_ref)
    parser.add_argument("--cache-dir", default=settings.predyktor_archive_cache_dir)
    args = parser.parse_args()

    manifest = sync_predyktor_archives(
        Path(args.cache_dir), repository=args.repository, ref=args.ref
    )
    summary = {
        "status": "synced",
        "repository": manifest.repository,
        "requested_ref": manifest.requested_ref,
        "commit_sha": manifest.commit_sha,
        "synced_at": manifest.synced_at,
        "file_count": len(manifest.files),
        "row_count": sum(item.row_count for item in manifest.files),
        "missing_provider_rows": sum(item.missing_provider_rows for item in manifest.files),
        "files": [item.model_dump(mode="json") for item in manifest.files],
        "commercially_eligible_rows": 0,
        "note": "All current source-provider policies remain blocked pending rights review.",
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
