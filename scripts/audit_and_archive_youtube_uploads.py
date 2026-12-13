"""Audit channel uploads; optionally set every non-private upload to private."""

import argparse
import json
from pathlib import Path

from app.settings import settings
from platforms.youtube.channel_management import list_channel_uploads, make_uploads_private
from platforms.youtube.oauth import build_youtube_data_service


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inventory the configured YouTube channel and optionally make old uploads private."
    )
    parser.add_argument("--apply", action="store_true", help="Apply private visibility to non-private uploads.")
    parser.add_argument(
        "--confirm-channel-handle",
        default="",
        help="Must exactly match YOUTUBE_EXPECTED_CHANNEL_HANDLE when --apply is used.",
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
    report = audit.to_dict()
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(json.dumps({
        "channel": report["channel"],
        "upload_count": report["upload_count"],
        "visible_to_api_count": report["visible_to_api_count"],
        "privacy_counts": report["privacy_counts"],
        "unavailable_video_count": len(report["unavailable_video_ids"]),
        "report_path": str(output_path),
    }, indent=2, ensure_ascii=False))

    if not args.apply:
        print("Dry run only. No video visibility was changed.")
        return

    candidates = [upload for upload in audit.uploads if upload.privacy_status != "private"]
    changed = make_uploads_private(youtube, candidates)
    final_audit = list_channel_uploads(youtube)
    final_report = final_audit.to_dict()
    output_path.write_text(
        json.dumps(final_report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "updated_count": len(changed),
        "remaining_non_private_count": (
            final_report["privacy_counts"]["public"] + final_report["privacy_counts"]["unlisted"]
            + final_report["privacy_counts"]["unknown"]
        ),
        "updated_videos": changed,
        "message": "Final inventory refreshed after API-confirmed updates.",
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
