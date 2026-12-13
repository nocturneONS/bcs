from pathlib import Path
from typing import Any

from app.settings import settings

YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]


def load_youtube_credentials(token_path: str | Path | None = None) -> Any:
    """Load and refresh user OAuth credentials; service accounts are not supported here."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    path = Path(token_path or settings.youtube_token_path)
    if not path.is_file():
        raise FileNotFoundError(
            f"YouTube OAuth token not found at {path}. Run scripts/authorize_youtube.py first."
        )

    credentials = Credentials.from_authorized_user_file(str(path), YOUTUBE_SCOPES)
    if credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(credentials.to_json(), encoding="utf-8")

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
