from platforms.youtube.channel_management import YouTubeUpload
from scripts.audit_and_archive_youtube_uploads import (
    is_archivable,
    is_before_cutoff,
    parse_cutoff,
    parse_published_at,
)


def test_cutoff_is_timezone_aware():
    cutoff = parse_cutoff("2026-12-14T00:00:00+01:00")
    assert cutoff.tzinfo is not None


def test_legacy_archive_cutoff_includes_only_pre_cutoff_uploads():
    cutoff = parse_cutoff("2026-12-14T00:00:00+01:00")
    old_upload = YouTubeUpload(
        "old", "Old video", "public", published_at="2026-12-13T21:59:59Z"
    )
    future_upload = YouTubeUpload(
        "new", "New BCS Short", "public", published_at="2026-12-13T23:00:00Z"
    )
    missing_date = YouTubeUpload("missing", "No date", "public")
    invalid_date = YouTubeUpload("invalid", "Invalid date", "public", published_at="not-a-date")

    assert is_before_cutoff(old_upload, cutoff)
    assert not is_before_cutoff(future_upload, cutoff)
    assert not is_before_cutoff(missing_date, cutoff)
    assert not is_before_cutoff(invalid_date, cutoff)
    assert is_archivable(old_upload, cutoff)
    assert not is_archivable(
        YouTubeUpload("private", "Private", "private", published_at="2020-01-01T00:00:00Z"),
        cutoff,
    )
    assert parse_published_at(invalid_date.published_at, cutoff) is None


def test_cutoff_handles_utc_and_local_time_equivalence():
    cutoff = parse_cutoff("2026-12-14T00:00:00+01:00")
    same_instant = YouTubeUpload(
        "same", "At cutoff", "public", published_at="2026-12-13T23:00:00Z"
    )

    assert not is_before_cutoff(same_instant, cutoff)
