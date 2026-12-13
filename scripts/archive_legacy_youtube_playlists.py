"""Audit and privatize the two explicitly approved legacy SprayLore playlists."""

import argparse
import json
from datetime import datetime
from pathlib import Path

from app.settings import settings
from platforms.youtube.channel_management import (
    YouTubePlaylist,
    list_channel_playlists,
    make_playlists_private,
)
from platforms.youtube.oauth import build_youtube_data_service

# These immutable IDs and exact titles came from the verified 2026-12-13 channel audit.
# Never broaden this set automatically: new playlists must remain untouched.
LEGACY_PLAYLIST_TARGETS = {
    "PLgzDN3yDjQRRUB6Zgc7L4RvsoywCRDxbT": {
        "title": "czilaucik",
        "published_at": "2015-07-22T20:03:31.159898Z",
    },
    "PLgzDN3yDjQRTwTcD3-Sf_5Fp1FKxPFHQF": {
        "title": "dziwne tenis",
        "published_at": "2015-02-05T16:44:21.033037Z",
    },
}
EXPECTED_IDS_CONFIRMATION = ",".join(LEGACY_PLAYLIST_TARGETS)
LEGACY_CUTOFF = datetime.fromisoformat("2026-12-14T00:00:00+01:00")


def parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed


def select_approved_targets(playlists: list[YouTubePlaylist]) -> list[YouTubePlaylist]:
    by_id = {playlist.playlist_id: playlist for playlist in playlists}
    selected: list[YouTubePlaylist] = []

    for playlist_id, expected in LEGACY_PLAYLIST_TARGETS.items():
        playlist = by_id.get(playlist_id)
        if playlist is None:
            raise RuntimeError(f"Approved legacy playlist is missing from inventory: {playlist_id}")
        if playlist.title != expected["title"]:
            raise RuntimeError(
                f"Playlist title mismatch for {playlist_id}: expected "
                f"{expected['title']!r}, got {playlist.title!r}."
            )

        published_at = parse_timestamp(playlist.published_at)
        if published_at is None:
            raise RuntimeError(f"Playlist {playlist_id} has no valid timezone-aware creation date.")
        if published_at >= LEGACY_CUTOFF:
            raise RuntimeError(f"Playlist {playlist_id} is not older than the approved legacy cutoff.")

        expected_published_at = parse_timestamp(expected["published_at"])
        if published_at != expected_published_at:
            raise RuntimeError(
                f"Playlist creation date changed for {playlist_id}; refusing to apply."
            )
        if playlist.privacy_status not in {"public", "unlisted", "private"}:
            raise RuntimeError(
                f"Playlist {playlist_id} has unknown privacy status; refusing to apply."
            )
        selected.append(playlist)

    return selected


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Audit or privatize only the two approved legacy SprayLore playlists."
    )
    parser.add_argument("--apply", action="store_true", help="Apply private playlist visibility.")
    parser.add_argument(
        "--confirm-channel-handle",
        default="",
        help="Must exactly match YOUTUBE_EXPECTED_CHANNEL_HANDLE when --apply is used.",
    )
    parser.add_argument(
        "--confirm-playlist-ids",
        default="",
        help="Must exactly match the two approved legacy playlist IDs, comma-separated.",
    )
    parser.add_argument(
        "--output",
        default=".cache/youtube-legacy-playlist-privacy-audit.json",
        help="Path for the JSON audit report.",
    )
    args = parser.parse_args()

    if args.apply:
        if args.confirm_channel_handle != settings.youtube_expected_channel_handle:
            raise SystemExit(
                "Refusing to change playlist privacy: channel-handle confirmation does not match."
            )
        if args.confirm_playlist_ids != EXPECTED_IDS_CONFIRMATION:
            raise SystemExit(
                "Refusing to change playlist privacy: playlist-ID confirmation does not match."
            )

    youtube = build_youtube_data_service()
    audit = list_channel_playlists(youtube)
    selected = select_approved_targets(audit.playlists)
    selected_ids = {playlist.playlist_id for playlist in selected}

    report = {
        "channel": audit.channel,
        "approved_legacy_targets": [
            {
                **playlist.__dict__,
                "selected_for_private_visibility": True,
            }
            for playlist in selected
        ],
        "inventory_playlist_count": len(audit.playlists),
        "privacy_counts_before": audit.to_dict()["privacy_counts"],
        "apply_requested": args.apply,
        "cutoff": LEGACY_CUTOFF.isoformat(),
        "message": "Dry run only. No playlist settings or contents were changed.",
    }

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not args.apply:
        output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps({
            "channel": report["channel"],
            "inventory_playlist_count": report["inventory_playlist_count"],
            "approved_legacy_target_count": len(selected_ids),
            "targets": [
                {
                    "playlist_id": playlist.playlist_id,
                    "title": playlist.title,
                    "privacy_status": playlist.privacy_status,
                }
                for playlist in selected
            ],
            "message": report["message"],
            "report_path": str(output_path),
        }, indent=2, ensure_ascii=False))
        return

    result = make_playlists_private(youtube, selected)
    # YouTube update calls returned success, but the prior post-update inventory was
    # inconsistent. Verify exact playlist resources individually; do not infer success
    # from the update response alone.
    from platforms.youtube.channel_management import get_channel_playlist_by_id

    final_targets = []
    remaining_non_private = []
    verification_errors = []
    verified_private_count = 0

    for playlist_id, expected in LEGACY_PLAYLIST_TARGETS.items():
        try:
            final_playlist = get_channel_playlist_by_id(youtube, playlist_id)
            if final_playlist is None:
                remaining_non_private.append(playlist_id)
                verification_errors.append({
                    "playlist_id": playlist_id,
                    "error": "playlist_not_returned_by_direct_id_lookup",
                })
                continue
            if final_playlist.title != expected["title"]:
                raise RuntimeError(
                    f"Title mismatch after update: expected {expected['title']!r}, "
                    f"got {final_playlist.title!r}."
                )
            final_targets.append(final_playlist)
            if final_playlist.privacy_status == "private":
                verified_private_count += 1
            else:
                remaining_non_private.append(playlist_id)
        except Exception as exc:
            remaining_non_private.append(playlist_id)
            verification_errors.append({
                "playlist_id": playlist_id,
                "error": str(exc),
            })

    final_audit = list_channel_playlists(youtube)
    report.update({
        "privacy_counts_after_inventory": final_audit.to_dict()["privacy_counts"],
        "direct_verification": [
            {
                "playlist_id": playlist.playlist_id,
                "title": playlist.title,
                "privacy_status": playlist.privacy_status,
            }
            for playlist in final_targets
        ],
        "verification_errors": verification_errors,
        "verified_private_count": verified_private_count,
        "updated_playlists": result["updated"],
        "skipped_playlists": result["skipped"],
        "failed_playlists": result["failed"],
        "remaining_non_private_target_ids": remaining_non_private,
        "message": (
            "All approved legacy playlists are confirmed private."
            if verified_private_count == len(LEGACY_PLAYLIST_TARGETS)
            and not remaining_non_private and not result["failed"]
            else "Playlist archival incomplete; inspect the per-playlist results."
        ),
    })

    print(json.dumps({
        "updated_count": len(result["updated"]),
        "skipped_count": len(result["skipped"]),
        "failed_count": len(result["failed"]),
        "verified_private_count": verified_private_count,
        "remaining_non_private_target_ids": remaining_non_private,
        "verification_errors": verification_errors,
        "direct_verification": report["direct_verification"],
        "message": report["message"],
        "report_path": str(output_path),
    }, indent=2, ensure_ascii=False))

    if verified_private_count != len(LEGACY_PLAYLIST_TARGETS) or remaining_non_private or result["failed"]:
        raise SystemExit(1)

    output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(json.dumps({
        "updated_count": len(result["updated"]),
        "skipped_count": len(result["skipped"]),
        "failed_count": len(result["failed"]),
        "remaining_non_private_target_ids": remaining_non_private,
        "updated_playlists": result["updated"],
        "skipped_playlists": result["skipped"],
        "failed_playlists": result["failed"],
        "direct_verification": report["direct_verification"],
        "verification_errors": verification_errors,
        "message": report["message"],
        "report_path": str(output_path),
    }, indent=2, ensure_ascii=False))

    if remaining_non_private or result["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
