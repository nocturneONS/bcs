from pydantic import BaseModel, Field


class InstagramReelMetadata(BaseModel):
    """Platform-specific metadata contract; Graph API publishing is a later milestone."""

    caption: str = Field(default="", max_length=2200)
    share_to_feed: bool = True
    cover_url: str | None = None


def build_reel_payload(metadata: InstagramReelMetadata, video_url: str) -> dict[str, object]:
    if not video_url.startswith("https://"):
        raise ValueError("Instagram publishing requires a publicly reachable HTTPS video URL.")

    payload: dict[str, object] = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": metadata.caption,
        "share_to_feed": metadata.share_to_feed,
    }
    if metadata.cover_url:
        payload["cover_url"] = metadata.cover_url
    return payload
