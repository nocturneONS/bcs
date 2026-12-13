from platforms.youtube.channel_management import (
    YouTubeUpload,
    list_channel_uploads,
    make_uploads_private,
)


class Request:
    def __init__(self, payload):
        self.payload = payload

    def execute(self):
        return self.payload


class Channels:
    def list(self, **kwargs):
        return Request({
            "items": [{
                "id": "UC-test",
                "snippet": {"title": "SprayLore", "customUrl": "@SprayLore"},
                "contentDetails": {"relatedPlaylists": {"uploads": "UU-test"}},
            }]
        })


class PlaylistItems:
    def list(self, **kwargs):
        return Request({"items": [
            {"contentDetails": {"videoId": "public-1"}, "snippet": {}},
            {"contentDetails": {"videoId": "private-1"}, "snippet": {}},
            {"contentDetails": {"videoId": "unlisted-1"}, "snippet": {}},
            {"contentDetails": {"videoId": "unknown-1"}, "snippet": {}},
        ]})


class Videos:
    def __init__(self):
        self.updates = []

    def list(self, **kwargs):
        return Request({"items": [
            {
                "id": "public-1",
                "snippet": {"title": "Public", "publishedAt": "2020-01-01T00:00:00Z"},
                "status": {
                    "privacyStatus": "public",
                    "embeddable": True,
                    "license": "creativeCommon",
                    "publicStatsViewable": True,
                    "selfDeclaredMadeForKids": False,
                    "containsSyntheticMedia": True,
                },
            },
            {
                "id": "private-1",
                "snippet": {"title": "Private", "publishedAt": "2020-01-02T00:00:00Z"},
                "status": {"privacyStatus": "private"},
            },
            {
                "id": "unlisted-1",
                "snippet": {"title": "Unlisted", "publishedAt": "2020-01-03T00:00:00Z"},
                "status": {"privacyStatus": "unlisted"},
            },
            {
                "id": "unknown-1",
                "snippet": {"title": "Unknown", "publishedAt": "2020-01-04T00:00:00Z"},
                "status": {},
            },
        ]})

    def update(self, **kwargs):
        self.updates.append(kwargs)
        return Request({"status": {"privacyStatus": "private"}})


class YouTube:
    def __init__(self):
        self.video_resource = Videos()

    def channels(self):
        return Channels()

    def playlistItems(self):
        return PlaylistItems()

    def videos(self):
        return self.video_resource


def test_inventory_uses_channel_uploads_playlist_and_reports_visibility(monkeypatch):
    from app.settings import settings
    monkeypatch.setattr(settings, "youtube_expected_channel_handle", "@SprayLore")
    monkeypatch.setattr(settings, "youtube_expected_channel_id", "UC-test")

    audit = list_channel_uploads(YouTube())

    assert audit.channel["channel_id"] == "UC-test"
    assert len(audit.uploads) == 4
    assert audit.to_dict()["privacy_counts"] == {
        "public": 1, "unlisted": 1, "private": 1, "unknown": 1
    }
    public = next(item for item in audit.uploads if item.video_id == "public-1")
    assert public.published_at == "2020-01-01T00:00:00Z"
    assert public.status_fields == {
        "embeddable": True,
        "license": "creativeCommon",
        "publicStatsViewable": True,
        "selfDeclaredMadeForKids": False,
        "containsSyntheticMedia": True,
    }


def test_private_archival_updates_only_public_and_unlisted_uploads():
    youtube = YouTube()
    uploads = [
        YouTubeUpload(
            "public-1",
            "Public",
            "public",
            status_fields={
                "embeddable": True,
                "license": "creativeCommon",
                "publicStatsViewable": True,
                "selfDeclaredMadeForKids": False,
                "containsSyntheticMedia": True,
            },
        ),
        YouTubeUpload("private-1", "Private", "private"),
        YouTubeUpload("unlisted-1", "Unlisted", "unlisted"),
        YouTubeUpload("unknown-1", "Unknown", "unknown"),
    ]

    changed = make_uploads_private(youtube, uploads)

    assert [item["video_id"] for item in changed] == ["public-1", "unlisted-1"]
    assert len(youtube.video_resource.updates) == 2
    public_status = youtube.video_resource.updates[0]["body"]["status"]
    assert public_status == {
        "privacyStatus": "private",
        "embeddable": True,
        "license": "creativeCommon",
        "publicStatsViewable": True,
        "selfDeclaredMadeForKids": False,
        "containsSyntheticMedia": True,
    }
    assert youtube.video_resource.updates[1]["body"]["status"] == {"privacyStatus": "private"}
    assert all(call["part"] == "status" for call in youtube.video_resource.updates)
