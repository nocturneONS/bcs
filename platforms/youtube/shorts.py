import json
import mimetypes
import subprocess
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.settings import settings
from core.rights import AssetRights, assert_assets_publishable
from video_factory.specs import ShortVideoSpec, VideoProbe


class YouTubeShortMetadata(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=5000)
    tags: list[str] = Field(default_factory=list, max_length=30)
    category_id: str = "17"  # Sports
    privacy_status: Literal["private", "unlisted", "public"] = "private"
    made_for_kids: bool = False


def probe_video(path: str | Path) -> ShortVideoSpec:
    """Read media properties with ffprobe and enforce Shorts aspect/duration constraints."""
    video_path = Path(path)
    if not video_path.is_file():
        raise FileNotFoundError(f"Video file does not exist: {video_path}")

    command = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height:format=duration",
        "-of", "json",
        str(video_path),
    ]
    completed = subprocess.run(command, check=True, capture_output=True, text=True)
    payload = json.loads(completed.stdout)
    streams = payload.get("streams", [])
    if not streams:
        raise ValueError("No video stream found in the supplied media file.")

    probe = VideoProbe(
        width=int(streams[0]["width"]),
        height=int(streams[0]["height"]),
        duration_seconds=float(payload["format"]["duration"]),
    )
    return ShortVideoSpec.from_probe(probe)


def upload_youtube_short(
    video_path: str | Path,
    metadata: YouTubeShortMetadata,
    *,
    rights_records: list[AssetRights],
    human_approved: bool,
    publishing_enabled: bool | None = None,
    credentials: Any | None = None,
    youtube_service: Any | None = None,
) -> dict[str, Any]:
    """Upload a rights-cleared Short. Disabled by default and requires explicit approval."""
    enabled = settings.youtube_publishing_enabled if publishing_enabled is None else publishing_enabled
    if not enabled:
        raise RuntimeError("YouTube publishing is disabled. Set YOUTUBE_PUBLISHING_ENABLED=true.")
    if not human_approved:
        raise PermissionError("Human approval is required before upload.")

    assert_assets_publishable(rights_records, "youtube_shorts")
    probe_video(video_path)

    from googleapiclient.http import MediaFileUpload

    if youtube_service is None:
        from platforms.youtube.oauth import build_youtube_data_service
        youtube_service = build_youtube_data_service(credentials)

    from platforms.youtube.oauth import verify_expected_upload_channel

    verify_expected_upload_channel(youtube_service)

    mime_type = mimetypes.guess_type(str(video_path))[0] or "video/mp4"
    request = youtube_service.videos().insert(
        part="snippet,status",
        body={
            "snippet": {
                "title": metadata.title,
                "description": metadata.description,
                "tags": metadata.tags,
                "categoryId": metadata.category_id,
            },
            "status": {
                "privacyStatus": metadata.privacy_status,
                "selfDeclaredMadeForKids": metadata.made_for_kids,
            },
        },
        media_body=MediaFileUpload(
            str(video_path),
            mimetype=mime_type,
            chunksize=8 * 1024 * 1024,
            resumable=True,
        ),
    )

    response = None
    while response is None:
        _, response = request.next_chunk()

    if not response or not response.get("id"):
        raise RuntimeError("YouTube upload finished without returning a video ID.")
    return response
