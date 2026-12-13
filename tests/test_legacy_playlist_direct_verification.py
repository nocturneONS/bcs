from unittest.mock import Mock

from platforms.youtube.channel_management import get_channel_playlist_by_id


def test_get_playlist_by_id_returns_private_status():
    service = Mock()
    service.channels.return_value.list.return_value.execute.return_value = {
        "items": [{
            "id": "UCYdYDV5pqAkL2-ttgQwMLBQ",
            "snippet": {"title": "SprayLore", "customUrl": "@spraylore"},
            "contentDetails": {"relatedPlaylists": {"uploads": "uploads-id"}},
        }]
    }
    service.playlists.return_value.list.return_value.execute.return_value = {
        "items": [{
            "id": "PLgzDN3yDjQRRUB6Zgc7L4RvsoywCRDxbT",
            "snippet": {
                "channelId": "UCYdYDV5pqAkL2-ttgQwMLBQ",
                "title": "czilaucik",
                "description": "",
                "publishedAt": "2015-07-22T20:03:31.159898Z",
            },
            "status": {"privacyStatus": "private"},
            "contentDetails": {"itemCount": 1},
        }]
    }

    playlist = get_channel_playlist_by_id(
        service, "PLgzDN3yDjQRRUB6Zgc7L4RvsoywCRDxbT"
    )

    assert playlist is not None
    assert playlist.playlist_id == "PLgzDN3yDjQRRUB6Zgc7L4RvsoywCRDxbT"
    assert playlist.title == "czilaucik"
    assert playlist.privacy_status == "private"
