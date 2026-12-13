from datetime import datetime

from platforms.youtube.channel_management import YouTubeUpload


def parse_cutoff(value: str) -> datetime:
    """Parse an ISO-8601 cutoff that must include an explicit timezone."""
    try:
        cutoff = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Cutoff must be an ISO-8601 datetime with timezone.") from exc
    if cutoff.tzinfo is None:
        raise ValueError("Cutoff must include a timezone.")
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
