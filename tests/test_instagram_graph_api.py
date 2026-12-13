import httpx
import pytest

from core.rights import AssetRights
from platforms.instagram.graph_api import (
    InstagramGraphAPIError,
    InstagramGraphClient,
    build_reel_payload,
)
from platforms.instagram.reels import InstagramReelMetadata


def make_client(handler, *, access_token="test-token"):
    return InstagramGraphClient(
        access_token=access_token,
        instagram_user_id="123456",
        api_version="v27.0",
        transport=httpx.MockTransport(handler),
    )


def test_build_reel_payload_requires_public_https_url():
    payload = build_reel_payload(InstagramReelMetadata(caption="Tennis"), "https://cdn.example/video.mp4")
    assert payload["media_type"] == "REELS"
    assert payload["video_url"] == "https://cdn.example/video.mp4"

    with pytest.raises(ValueError):
        build_reel_payload(InstagramReelMetadata(), "http://localhost/video.mp4")


def test_verify_account_checks_configured_identity_and_professional_type():
    def handler(request):
        assert request.url.path == "/v27.0/me"
        assert request.headers["authorization"] == "Bearer test-token"
        return httpx.Response(200, json={
            "user_id": "123456",
            "username": "bettercourtside",
            "account_type": "BUSINESS",
        })

    with make_client(handler) as client:
        account = client.verify_account()

    assert account == {
        "user_id": "123456",
        "username": "bettercourtside",
        "account_type": "BUSINESS",
    }


def test_graph_api_errors_are_reported_without_echoing_access_token():
    def handler(request):
        return httpx.Response(400, json={
            "error": {"message": "Invalid parameter", "code": 100}
        })

    with make_client(handler) as client:
        with pytest.raises(InstagramGraphAPIError) as error:
            client.verify_account()

    assert error.value.error_code == 100
    assert "test-token" not in str(error.value)


def test_publish_reel_requires_both_flags_and_human_approval(monkeypatch):
    from app.settings import settings

    monkeypatch.setattr(settings, "publishing_enabled", True)
    monkeypatch.setattr(settings, "instagram_publishing_enabled", False)

    def handler(request):
        raise AssertionError("No API request should be sent while publishing is disabled.")

    with make_client(handler) as client:
        with pytest.raises(RuntimeError, match="publishing is disabled"):
            client.publish_reel(
                InstagramReelMetadata(),
                "https://cdn.example/video.mp4",
                rights_records=[AssetRights("owned", ("instagram_reels",))],
                human_approved=True,
            )

    monkeypatch.setattr(settings, "instagram_publishing_enabled", True)
    with make_client(handler) as client:
        with pytest.raises(PermissionError, match="Human approval"):
            client.publish_reel(
                InstagramReelMetadata(),
                "https://cdn.example/video.mp4",
                rights_records=[AssetRights("owned", ("instagram_reels",))],
                human_approved=False,
            )


def test_publish_reel_checks_rights_before_network_requests(monkeypatch):
    from app.settings import settings

    monkeypatch.setattr(settings, "publishing_enabled", True)
    monkeypatch.setattr(settings, "instagram_publishing_enabled", True)

    def handler(request):
        raise AssertionError("Rights must be checked before the first API call.")

    with make_client(handler) as client:
        with pytest.raises(PermissionError):
            client.publish_reel(
                InstagramReelMetadata(),
                "https://cdn.example/video.mp4",
                rights_records=[AssetRights("unknown", ("instagram_reels",))],
                human_approved=True,
            )
