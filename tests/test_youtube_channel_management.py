from platforms.youtube.channel_management import (
    YouTubePlaylist,
    YouTubeUpload,
    list_channel_playlists,
    list_channel_uploads,
    make_playlists_private,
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


class Playlists:
    def __init__(self):
        self.calls = []
        self.updates = []

    def list(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs.get("pageToken") == "page-2":
            return Request({"items": [{
                "id": "PL-private",
                "snippet": {
                    "title": "Old drafts",
                    "description": "Private archive",
                    "publishedAt": "2021-02-01T00:00:00Z",
                },
                "status": {"privacyStatus": "private"},
                "contentDetails": {"itemCount": 2},
            }]})
        return Request({
            "items": [
                {
                    "id": "PL-public",
                    "snippet": {
                        "title": "Public collection",
                        "description": "A public playlist",
                        "publishedAt": "2020-01-01T00:00:00Z",
                        "defaultLanguage": "en",
                    },
                    "localizations": {
                        "en": {
                            "title": "Public collection",
                            "description": "A public playlist",
                        },
                        "pl": {
                            "title": "Publiczna kolekcja",
                            "description": "Publiczna playlista",
                        },
                    },
                    "status": {"privacyStatus": "public"},
                    "contentDetails": {"itemCount": 8},
                },
                {
                    "id": "PL-unlisted",
                    "snippet": {"title": "Unlisted collection"},
                    "status": {"privacyStatus": "unlisted"},
                    "contentDetails": {"itemCount": "3"},
                },
                {
                    "id": "PL-unknown",
                    "snippet": {"title": "Unknown state"},
                    "status": {},
                    "contentDetails": {},
                },
            ],
            "nextPageToken": "page-2",
        })

    def update(self, **kwargs):
        self.updates.append(kwargs)
        return Request({"status": {"privacyStatus": "private"}})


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
        self.playlist_resource = Playlists()

    def channels(self):
        return Channels()

    def playlistItems(self):
        return PlaylistItems()

    def playlists(self):
        return self.playlist_resource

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


def test_playlist_inventory_is_read_only_and_paginates(monkeypatch):
    from app.settings import settings
    monkeypatch.setattr(settings, "youtube_expected_channel_handle", "@SprayLore")
    monkeypatch.setattr(settings, "youtube_expected_channel_id", "UC-test")
    youtube = YouTube()

    audit = list_channel_playlists(youtube)
    report = audit.to_dict()

    assert audit.channel["channel_id"] == "UC-test"
    assert report["playlist_count"] == 4
    assert report["privacy_counts"] == {
        "public": 1, "unlisted": 1, "private": 1, "unknown": 1
    }
    assert [item["title"] for item in report["playlists"]] == [
        "Public collection", "Unlisted collection", "Unknown state", "Old drafts"
    ]
    assert [item["item_count"] for item in report["playlists"]] == [8, 3, 0, 2]
    public = audit.playlists[0]
    assert public.default_language == "en"
    assert public.localizations["pl"]["title"] == "Publiczna kolekcja"
    assert [call["mine"] for call in youtube.playlist_resource.calls] == [True, True]
    assert all(call["part"] == "snippet,status,contentDetails,localizations"
               for call in youtube.playlist_resource.calls)
    assert youtube.video_resource.updates == []
    assert youtube.playlist_resource.updates == []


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


def test_make_playlists_private_preserves_required_and_localized_snippet_metadata():
    youtube = YouTube()
    targets = [
        YouTubePlaylist(
            "PL-public",
            "Public collection",
            "public",
            8,
            description="A public playlist",
            default_language="en",
            localizations={
                "en": {
                    "title": "Public collection",
                    "description": "A public playlist",
                },
                "pl": {
                    "title": "Publiczna kolekcja",
                    "description": "Publiczna playlista",
                },
            },
        ),
        YouTubePlaylist("PL-unlisted", "Unlisted collection", "unlisted", 3),
        YouTubePlaylist("PL-private", "Old drafts", "private", 2),
        YouTubePlaylist("PL-unknown", "Unknown state", "unknown", 0),
    ]

    result = make_playlists_private(youtube, targets)

    assert [item["playlist_id"] for item in result["updated"]] == [
        "PL-public", "PL-unlisted"
    ]
    assert [item["reason"] for item in result["skipped"]] == [
        "already_private", "unknown_privacy_status"
    ]
    assert result["failed"] == []
    assert len(youtube.playlist_resource.updates) == 2
    assert youtube.playlist_resource.updates[0] == {
        "part": "snippet,status,localizations",
        "body": {
            "id": "PL-public",
            "snippet": {
                "title": "Public collection",
                "description": "A public playlist",
                "defaultLanguage": "en",
            },
            "status": {"privacyStatus": "private"},
            "localizations": {
                "en": {
                    "title": "Public collection",
                    "description": "A public playlist",
                },
                "pl": {
                    "title": "Publiczna kolekcja",
                    "description": "Publiczna playlista",
                },
            },
        },
    }
    assert youtube.playlist_resource.updates[1] == {
        "part": "snippet,status",
        "body": {
            "id": "PL-unlisted",
            "snippet": {
                "title": "Unlisted collection",
                "description": "",
            },
            "status": {"privacyStatus": "private"},
        },
    }
    assert youtube.video_resource.updates == []


def test_make_playlists_private_refuses_to_drop_localizations_without_default_language():
    youtube = YouTube()
    targets = [
        YouTubePlaylist(
            "PL-localized",
            "Localized collection",
            "public",
            1,
            localizations={
                "pl": {"title": "Kolekcja", "description": ""},
            },
        )
    ]

    result = make_playlists_private(youtube, targets)

    assert result["updated"] == []
    assert result["skipped"] == []
    assert len(result["failed"]) == 1
    assert "no defaultLanguage" in result["failed"][0]["error"]
    assert youtube.playlist_resource.updates == []
