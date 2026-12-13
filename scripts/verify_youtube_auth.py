"""Read-only check of the YouTube channel authorized by the configured OAuth token."""

from app.settings import settings
from platforms.youtube.oauth import build_youtube_data_service, verify_expected_upload_channel


def main() -> None:
    if not settings.youtube_token_json.strip():
        from pathlib import Path

        if not Path(settings.youtube_token_path).is_file():
            raise SystemExit(
                "Missing YouTube OAuth credentials. Configure YOUTUBE_TOKEN_JSON "
                "or provide the local token file."
            )

    youtube = build_youtube_data_service()
    channel = verify_expected_upload_channel(youtube)
    print(
        "Verified YouTube channel: "
        f"{channel['title']} | {settings.youtube_expected_channel_handle} | "
        f"{channel['channel_id']}"
    )
    print("Read-only verification complete. No video was uploaded or published.")


if __name__ == "__main__":
    main()
