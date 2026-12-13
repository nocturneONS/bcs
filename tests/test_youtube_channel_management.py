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
        ]})


class Videos:
    def __init__(self):
        self.updates = []

    def list(self, **kwargs):
        return Request({"items": [
            {"id": "public-1", "snippet": {"title": "Public"}, "status": {"privacyStatus": "public"}},
            {"id": "private-1", "snippet": {"title": "Private"}, "status": {"privacyStatus": "private"}},
            {"id": "unlisted-1", "snippet": {"title": "Unlisted"}, "status": {"privacyStatus": "unlisted"}},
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
    assert len(audit.uploads) == 3
    assert audit.to_dict()["privacy_counts"] == {
        "public": 1, "unlisted": 1, "private": 1, "unknown": 0
    }


def test_private_archival_updates_only_non_private_uploads():
    youtube = YouTube()
    uploads = [
        YouTubeUpload("public-1", "Public", "public"),
        YouTubeUpload("private-1", "Private", "private"),
        YouTubeUpload("unlisted-1", "Unlisted", "unlisted"),
    ]

    changed = make_uploads_private(youtube, uploads)

    assert [item["video_id"] for item in changed] == ["public-1", "unlisted-1"]
    assert len(youtube.video_resource.updates) == 2
    assert all(call["part"] == "status" for call in youtube.video_resource.updates)
    assert all(
        call["body"]["status"] == {"privacyStatus": "private"}
        for call in youtube.video_resource.updates
    )
