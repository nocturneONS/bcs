import json

from google.oauth2.credentials import Credentials

from platforms.youtube import oauth


def test_load_credentials_from_json_secret(monkeypatch, tmp_path) -> None:
    expected_payload = {"client_id": "test-client", "refresh_token": "test-refresh-token"}
    fake_credentials = type("FakeCredentials", (), {"expired": False, "valid": True})()

    monkeypatch.setattr(
        oauth.settings,
        "youtube_token_json",
        json.dumps(expected_payload),
    )
    monkeypatch.setattr(
        Credentials,
        "from_authorized_user_info",
        lambda info, scopes: fake_credentials,
    )

    result = oauth.load_youtube_credentials(tmp_path / "missing-token.json")

    assert result is fake_credentials


def test_youtube_write_scope_is_included_for_video_privacy_updates():
    assert "https://www.googleapis.com/auth/youtube.force-ssl" in oauth.YOUTUBE_SCOPES
