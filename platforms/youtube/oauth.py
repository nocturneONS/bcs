import json
from pathlib import Path
from typing import Any

from app.settings import settings

YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]


def load_youtube_credentials(token_path: str | Path | None = None) -> Any:
    """Load and refresh user OAuth credentials from a secret or local token file."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    path = Path(token_path or settings.youtube_token_path)
    token_json = settings.youtube_token_json.strip()

    if token_json:
        try:
            token_info = json.loads(token_json)
            credentials = Credentials.from_authorized_user_info(token_info, YOUTUBE_SCOPES)
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            raise RuntimeError(
                "YOUTUBE_TOKEN_JSON must contain a valid Google OAuth authorized-user JSON object."
            ) from exc
    else:
        if not path.is_file():
            raise FileNotFoundError(
                f"YouTube OAuth token not found at {path}. Run scripts/authorize_youtube.py first "
                "or configure YOUTUBE_TOKEN_JSON."
            )
        credentials = Credentials.from_authorized_user_file(str(path), YOUTUBE_SCOPES)

    if credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(credentials.to_json(), encoding="utf-8")
        path.chmod(0o600)

    if not credentials.valid:
        raise RuntimeError("YouTube OAuth credentials are invalid or expired. Re-authorize.")

    return credentials


def build_youtube_data_service(credentials: Any | None = None) -> Any:
    from googleapiclient.discovery import build

    resolved_credentials = credentials or load_youtube_credentials()
    return build("youtube", "v3", credentials=resolved_credentials, cache_discovery=False)


def build_youtube_analytics_service(credentials: Any | None = None) -> Any:
    from googleapiclient.discovery import build

    resolved_credentials = credentials or load_youtube_credentials()
    return build(
        "youtubeAnalytics",
        "v2",
        credentials=resolved_credentials,
        cache_discovery=False,
    )


def verify_expected_upload_channel(youtube_service: Any) -> dict[str, str]:
    """Fail closed unless OAuth resolves to exactly the configured channel."""
    response = youtube_service.channels().list(
        part="id,snippet,contentDetails",
        mine=True,
        maxResults=50,
    ).execute()
    channels = response.get("items", [])
    expected_handle = settings.youtube_expected_channel_handle.casefold()
    expected_channel_id = settings.youtube_expected_channel_id.strip()

    if len(channels) != 1:
        raise RuntimeError(
            "OAuth must resolve to exactly one YouTube channel before upload. "
            f"Google returned {len(channels)} channels; refusing ambiguous publication."
        )

    channel = channels[0]
    snippet = channel.get("snippet", {})
    actual_handle = snippet.get("customUrl", "").casefold()
    channel_id = str(channel.get("id", ""))
    if not expected_handle or actual_handle != expected_handle:
        raise RuntimeError(
            "Authenticated channel does not match YOUTUBE_EXPECTED_CHANNEL_HANDLE. "
            f"Expected {settings.youtube_expected_channel_handle!r}, got "
            f"{snippet.get('customUrl')!r}."
        )
    if expected_channel_id and channel_id != expected_channel_id:
        raise RuntimeError(
            "Authenticated channel does not match YOUTUBE_EXPECTED_CHANNEL_ID. "
            f"Expected {expected_channel_id!r}, got {channel_id!r}."
        )

    uploads_playlist_id = (
        channel.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads", "")
    )
    return {
        "channel_id": channel_id,
        "title": snippet.get("title", ""),
        "handle": snippet.get("customUrl", ""),
        "uploads_playlist_id": uploads_playlist_id,
    }
