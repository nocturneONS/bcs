"""Audit channel uploads; archive only uploads present at approval time by default."""

import argparse
import json
from datetime import datetime
from pathlib import Path

from app.settings import settings
from platforms.youtube.channel_management import (
    YouTubeUpload,
    list_channel_uploads,
    make_uploads_private,
)
from platforms.youtube.oauth import build_youtube_data_service

DEFAULT_ARCHIVE_CUTOFF = "2026-12-14T00:00:00+01:00"


def parse_cutoff(value: str) -> datetime:
    try:
        cutoff = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "Cutoff must be an ISO-8601 datetime with timezone, e.g. 2026-12-14T00:00:00+01:00."
        ) from exc
    if cutoff.tzinfo is None:
        raise argparse.ArgumentTypeError("Cutoff must include a timezone.")
    return cutoff


def parse_published_at(value: str | None, cutoff: datetime) -> datetime | None:
    if not value:
        return None
    try:
        published_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=cutoff.tzinfo)
    return published_at


def is_before_cutoff(upload: YouTubeUpload, cutoff: datetime) -> bool:
    published_at = parse_published_at(upload.published_at, cutoff)
    return published_at is not None and published_at < cutoff


def is_archivable(upload: YouTubeUpload, cutoff: datetime) -> bool:
    return is_before_cutoff(upload, cutoff) and upload.privacy_status in {"public", "unlisted"}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inventory SprayLore uploads and optionally make approved legacy uploads private."
    )
    parser.add_argument("--apply", action="store_true", help="Apply private visibility to eligible legacy uploads.")
    parser.add_argument(
        "--confirm-channel-handle",
        default="",
        help="Must exactly match YOUTUBE_EXPECTED_CHANNEL_HANDLE when --apply is used.",
    )
    parser.add_argument(
        "--published-before",
        type=parse_cutoff,
        default=parse_cutoff(DEFAULT_ARCHIVE_CUTOFF),
        help=(
            "Only archive uploads published before this ISO-8601 timestamp. "
            f"Default: {DEFAULT_ARCHIVE_CUTOFF}"
        ),
    )
    parser.add_argument(
        "--output",
        default=".cache/youtube-upload-audit.json",
        help="Path for the JSON inventory report.",
    )
    args = parser.parse_args()

    if args.apply and args.confirm_channel_handle != settings.youtube_expected_channel_handle:
        raise SystemExit(
            "Refusing to change video privacy: --confirm-channel-handle must exactly match "
            "YOUTUBE_EXPECTED_CHANNEL_HANDLE."
        )

    youtube = build_youtube_data_service()
    audit = list_channel_uploads(youtube)
    eligible = [upload for upload in audit.uploads if is_before_cutoff(upload, args.published_before)]
    candidates = [upload for upload in eligible if upload.privacy_status in {"public", "unlisted"}]
    missing_date_count = sum(not upload.published_at for upload in audit.uploads)
    invalid_date_count = sum(
        bool(upload.published_at)
        and parse_published_at(upload.published_at, args.published_before) is None
        for upload in audit.uploads
    )
    report = audit.to_dict()
    report["archival_cutoff"] = args.published_before.isoformat()
    report["eligible_upload_count"] = len(eligible)
    report["eligible_non_private_count"] = len(candidates)
    report["skipped_missing_published_at_count"] = missing_date_count
    report["skipped_invalid_published_at_count"] = invalid_date_count
    report["skipped_after_cutoff_count"] = (
        len(audit.uploads) - len(eligible) - missing_date_count - invalid_date_count
    )
    report["skipped_unknown_privacy_count"] = sum(
        is_before_cutoff(upload, args.published_before)
        and upload.privacy_status not in {"public", "unlisted", "private"}
        for upload in audit.uploads
    )

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(json.dumps({
        "channel": report["channel"],
        "upload_count": report["upload_count"],
        "privacy_counts": report["privacy_counts"],
        "archival_cutoff": report["archival_cutoff"],
        "eligible_upload_count": report["eligible_upload_count"],
        "eligible_non_private_count": report["eligible_non_private_count"],
        "skipped_missing_published_at_count": report["skipped_missing_published_at_count"],
        "skipped_invalid_published_at_count": report["skipped_invalid_published_at_count"],
        "skipped_after_cutoff_count": report["skipped_after_cutoff_count"],
        "skipped_unknown_privacy_count": report["skipped_unknown_privacy_count"],
        "unavailable_video_count": len(report["unavailable_video_ids"]),
        "report_path": str(output_path),
    }, indent=2, ensure_ascii=False))

    if not args.apply:
        print("Dry run only. No video visibility was changed.")
        return

    changed = make_uploads_private(youtube, candidates)
    final_audit = list_channel_uploads(youtube)
    final_report = final_audit.to_dict()
    final_report["archival_cutoff"] = args.published_before.isoformat()
    final_report["eligible_upload_count"] = sum(
        is_before_cutoff(upload, args.published_before) for upload in final_audit.uploads
    )
    final_report["eligible_non_private_count"] = sum(
        is_archivable(upload, args.published_before) for upload in final_audit.uploads
    )
    final_report["skipped_missing_published_at_count"] = sum(
        not upload.published_at for upload in final_audit.uploads
    )
    final_report["skipped_invalid_published_at_count"] = sum(
        bool(upload.published_at)
        and parse_published_at(upload.published_at, args.published_before) is None
        for upload in final_audit.uploads
    )
    final_report["skipped_after_cutoff_count"] = (
        len(final_audit.uploads)
        - final_report["eligible_upload_count"]
        - final_report["skipped_missing_published_at_count"]
        - final_report["skipped_invalid_published_at_count"]
    )
    final_report["skipped_unknown_privacy_count"] = sum(
        is_before_cutoff(upload, args.published_before)
        and upload.privacy_status not in {"public", "unlisted", "private"}
        for upload in final_audit.uploads
    )
    output_path.write_text(
        json.dumps(final_report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "updated_count": len(changed),
        "remaining_eligible_non_private_count": final_report["eligible_non_private_count"],
        "skipped_unknown_privacy_count": final_report["skipped_unknown_privacy_count"],
        "updated_videos": changed,
        "message": "Final inventory refreshed after API-confirmed updates.",
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
