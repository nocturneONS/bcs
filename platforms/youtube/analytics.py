from datetime import date
from typing import Any


SHORTS_DAILY_METRICS = (
    "views,engagedViews,estimatedMinutesWatched,averageViewDuration,"
    "averageViewPercentage,subscribersGained,subscribersLost,uniques,likes,comments,shares"
)


def fetch_shorts_playback_report(
    start_date: date,
    end_date: date,
    *,
    analytics_service: Any | None = None,
) -> dict[str, Any]:
    """Return daily Shorts analytics, separated from other YouTube content types."""
    if end_date < start_date:
        raise ValueError("end_date must not be earlier than start_date")

    if analytics_service is None:
        from platforms.youtube.oauth import build_youtube_analytics_service
        analytics_service = build_youtube_analytics_service()

    report = analytics_service.reports().query(
        ids="channel==MINE",
        startDate=start_date.isoformat(),
        endDate=end_date.isoformat(),
        dimensions="day,creatorContentType",
        metrics=SHORTS_DAILY_METRICS,
    ).execute()

    headers = [header["name"] for header in report.get("columnHeaders", [])]
    rows = report.get("rows", [])
    content_rows = [dict(zip(headers, row)) for row in rows]
    shorts_rows = [row for row in content_rows if row.get("creatorContentType") == "SHORTS"]

    return {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "shorts": shorts_rows,
        "all_content_types": content_rows,
    }
