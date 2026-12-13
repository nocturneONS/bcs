"""Create a read-only visibility and contents audit for channel playlists."""

import argparse
import json
from pathlib import Path

from platforms.youtube.channel_management import list_channel_playlists
from platforms.youtube.oauth import build_youtube_data_service


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Read-only inventory of playlists owned by the configured YouTube channel."
    )
    parser.add_argument(
        "--output",
        default=".cache/youtube-playlist-audit.json",
        help="Path for the JSON playlist inventory report.",
    )
    args = parser.parse_args()

    audit = list_channel_playlists(build_youtube_data_service())
    report = audit.to_dict()

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print(json.dumps({
        "channel": report["channel"],
        "playlist_count": report["playlist_count"],
        "privacy_counts": report["privacy_counts"],
        "report_path": str(output_path),
        "message": "Read-only audit complete. No playlist settings or contents were changed.",
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
