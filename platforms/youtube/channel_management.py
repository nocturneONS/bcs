from dataclasses import asdict, dataclass, field
from typing import Any

from platforms.youtube.oauth import verify_expected_upload_channel

# Updating the status part resets some omitted properties to API defaults. Preserve these
# writable fields from the API response while changing only privacyStatus.
PRESERVED_STATUS_FIELDS = (
    "embeddable",
    "license",
    "publicStatsViewable",
    "selfDeclaredMadeForKids",
    "containsSyntheticMedia",
)


@dataclass(frozen=True)
class YouTubeUpload:
    video_id: str
    title: str
    privacy_status: str
    published_at: str | None = None
    description: str = ""
    status_fields: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class YouTubeUploadAudit:
    channel: dict[str, str]
    uploads: list[YouTubeUpload]
    unavailable_video_ids: list[str]

    def to_dict(self) -> dict[str, Any]:
        statuses = {"public": 0, "unlisted": 0, "private": 0, "unknown": 0}
        for upload in self.uploads:
            statuses[upload.privacy_status] = statuses.get(upload.privacy_status, 0) + 1
        return {
            "channel": self.channel,
            "upload_count": len(self.uploads) + len(self.unavailable_video_ids),
            "visible_to_api_count": len(self.uploads),
            "unavailable_video_ids": self.unavailable_video_ids,
            "privacy_counts": statuses,
            "uploads": [asdict(upload) for upload in self.uploads],
        }


@dataclass(frozen=True)
class YouTubePlaylist:
    playlist_id: str
    title: str
    privacy_status: str
    item_count: int
    description: str = ""
    published_at: str | None = None
    default_language: str | None = None
    localizations: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class YouTubePlaylistAudit:
    channel: dict[str, str]
    playlists: list[YouTubePlaylist]

    def to_dict(self) -> dict[str, Any]:
        statuses = {"public": 0, "unlisted": 0, "private": 0, "unknown": 0}
        for playlist in self.playlists:
            statuses[playlist.privacy_status] = statuses.get(playlist.privacy_status, 0) + 1
        return {
            "channel": self.channel,
            "playlist_count": len(self.playlists),
            "privacy_counts": statuses,
            "playlists": [asdict(playlist) for playlist in self.playlists],
        }


def list_channel_uploads(youtube_service: Any) -> YouTubeUploadAudit:
    """Inventory the authenticated channel's complete uploads playlist, including Shorts."""
    channel = verify_expected_upload_channel(youtube_service)
    playlist_id = channel.get("uploads_playlist_id")
    if not playlist_id:
        raise RuntimeError("YouTube did not return the channel's uploads playlist ID.")

    video_ids: list[str] = []
    page_token: str | None = None
    while True:
        response = youtube_service.playlistItems().list(
            part="snippet,contentDetails",
            playlistId=playlist_id,
            maxResults=50,
            pageToken=page_token,
        ).execute()
        for item in response.get("items", []):
            details = item.get("contentDetails", {})
            snippet = item.get("snippet", {})
            video_id = details.get("videoId") or snippet.get("resourceId", {}).get("videoId")
            if video_id and video_id not in video_ids:
                video_ids.append(video_id)
        page_token = response.get("nextPageToken")
        if not page_token:
            break

    uploads: list[YouTubeUpload] = []
    unavailable_ids: list[str] = []
    for offset in range(0, len(video_ids), 50):
        chunk = video_ids[offset:offset + 50]
        response = youtube_service.videos().list(
            part="snippet,status",
            id=",".join(chunk),
            maxResults=50,
        ).execute()
        found_ids: set[str] = set()
        for item in response.get("items", []):
            video_id = item.get("id")
            if not video_id:
                continue
            found_ids.add(video_id)
            snippet = item.get("snippet", {})
            status = item.get("status", {})
            preserved_status_fields = {
                name: status[name]
                for name in PRESERVED_STATUS_FIELDS
                if name in status
            }
            uploads.append(
                YouTubeUpload(
                    video_id=video_id,
                    title=snippet.get("title", ""),
                    privacy_status=status.get("privacyStatus", "unknown"),
                    published_at=snippet.get("publishedAt"),
                    description=snippet.get("description", ""),
                    status_fields=preserved_status_fields,
                )
            )
        unavailable_ids.extend(video_id for video_id in chunk if video_id not in found_ids)

    return YouTubeUploadAudit(
        channel={
            "channel_id": channel["channel_id"],
            "title": channel["title"],
            "handle": channel["handle"],
        },
        uploads=uploads,
        unavailable_video_ids=unavailable_ids,
    )


def get_channel_playlist_by_id(youtube_service: Any, playlist_id: str) -> YouTubePlaylist | None:
    """Fetch one owned playlist directly by immutable ID for authoritative verification."""
    channel = verify_expected_upload_channel(youtube_service)
    response = youtube_service.playlists().list(
        part="snippet,status,contentDetails,localizations",
        id=playlist_id,
        maxResults=1,
    ).execute()
    for item in response.get("items", []):
        if item.get("id") != playlist_id:
            continue
        snippet = item.get("snippet", {})
        status = item.get("status", {})
        details = item.get("contentDetails", {})
        # The ID lookup must still be scoped to the verified channel.
        if snippet.get("channelId") and snippet.get("channelId") != channel["channel_id"]:
            raise RuntimeError(f"Playlist {playlist_id} does not belong to the verified channel.")
        try:
            item_count = int(details.get("itemCount", 0) or 0)
        except (TypeError, ValueError):
            item_count = 0
        return YouTubePlaylist(
            playlist_id=playlist_id,
            title=snippet.get("title", ""),
            privacy_status=status.get("privacyStatus", "unknown"),
            item_count=item_count,
            description=snippet.get("description", ""),
            published_at=snippet.get("publishedAt"),
            default_language=snippet.get("defaultLanguage"),
            localizations=item.get("localizations", {}) or {},
        )
    return None


def list_channel_playlists(youtube_service: Any) -> YouTubePlaylistAudit:
    """Read playlist visibility and all metadata needed for a lossless privacy update."""
    channel = verify_expected_upload_channel(youtube_service)
    playlists: list[YouTubePlaylist] = []
    page_token: str | None = None

    while True:
        response = youtube_service.playlists().list(
            part="snippet,status,contentDetails,localizations",
            mine=True,
            maxResults=50,
            pageToken=page_token,
        ).execute()
        for item in response.get("items", []):
            playlist_id = item.get("id")
            if not playlist_id:
                continue
            snippet = item.get("snippet", {})
            status = item.get("status", {})
            content_details = item.get("contentDetails", {})
            try:
                item_count = int(content_details.get("itemCount", 0) or 0)
            except (TypeError, ValueError):
                item_count = 0

            playlists.append(
                YouTubePlaylist(
                    playlist_id=playlist_id,
                    title=snippet.get("title", ""),
                    privacy_status=status.get("privacyStatus", "unknown"),
                    item_count=item_count,
                    description=snippet.get("description", ""),
                    published_at=snippet.get("publishedAt"),
                    default_language=snippet.get("defaultLanguage"),
                    localizations=item.get("localizations", {}) or {},
                )
            )

        page_token = response.get("nextPageToken")
        if not page_token:
            break

    return YouTubePlaylistAudit(
        channel={
            "channel_id": channel["channel_id"],
            "title": channel["title"],
            "handle": channel["handle"],
        },
        playlists=playlists,
    )


def make_playlists_private(
    youtube_service: Any,
    playlists: list[YouTubePlaylist],
) -> dict[str, list[dict[str, str]]]:
    """Make only supplied public/unlisted playlists private without overwriting metadata."""
    updated: list[dict[str, str]] = []
    skipped: list[dict[str, str]] = []
    failed: list[dict[str, str]] = []

    for playlist in playlists:
        if playlist.privacy_status == "private":
            skipped.append({
                "playlist_id": playlist.playlist_id,
                "title": playlist.title,
                "reason": "already_private",
            })
            continue
        if playlist.privacy_status not in {"public", "unlisted"}:
            skipped.append({
                "playlist_id": playlist.playlist_id,
                "title": playlist.title,
                "reason": "unknown_privacy_status",
            })
            continue

        try:
            body: dict[str, Any] = {
                "id": playlist.playlist_id,
                "snippet": {
                    "title": playlist.title,
                    "description": playlist.description,
                },
                "status": {"privacyStatus": "private"},
            }
            if playlist.default_language:
                body["snippet"]["defaultLanguage"] = playlist.default_language

            # YouTube requires snippet.title on playlist updates; description and
            # defaultLanguage must be resubmitted to avoid clearing existing values.
            # Existing localizations must also be included, and require defaultLanguage.
            part = "snippet,status"
            if playlist.localizations:
                if not playlist.default_language:
                    raise RuntimeError(
                        "Playlist has localizations but no defaultLanguage; refusing "
                        "to risk deleting localized metadata."
                    )
                body["localizations"] = playlist.localizations
                part += ",localizations"

            response = youtube_service.playlists().update(
                part=part,
                body=body,
            ).execute()
            resulting_status = response.get("status", {}).get("privacyStatus")
            if resulting_status != "private":
                raise RuntimeError("YouTube did not confirm private playlist visibility.")
            updated.append({
                "playlist_id": playlist.playlist_id,
                "title": playlist.title,
            })
        except Exception as exc:
            failed.append({
                "playlist_id": playlist.playlist_id,
                "title": playlist.title,
                "error": str(exc),
            })

    return {"updated": updated, "skipped": skipped, "failed": failed}


def make_uploads_private(
    youtube_service: Any,
    uploads: list[YouTubeUpload],
) -> list[dict[str, str]]:
    """Set only public/unlisted uploads private and preserve other writable status fields."""
    changed: list[dict[str, str]] = []
    for upload in uploads:
        if upload.privacy_status not in {"public", "unlisted"}:
            continue
        status_body = {
            "privacyStatus": "private",
            **upload.status_fields,
        }
        response = youtube_service.videos().update(
            part="status",
            body={
                "id": upload.video_id,
                "status": status_body,
            },
        ).execute()
        resulting_status = response.get("status", {}).get("privacyStatus")
        if resulting_status != "private":
            raise RuntimeError(
                f"YouTube did not confirm private visibility for video {upload.video_id}."
            )
        changed.append({"video_id": upload.video_id, "title": upload.title})
    return changed
