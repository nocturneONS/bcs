import httpx
import pytest

from core.rights import AssetRights
from platforms.instagram.graph_api import (
    InstagramGraphAPIError,
    InstagramGraphClient,
    build_reel_payload,
    is_public_https_url,
)
from platforms.instagram.reels import InstagramReelMetadata


def make_client(handler, *, access_token="test-token"):
    return InstagramGraphClient(
        access_token=access_token,
        instagram_user_id="123456",
        api_version="v27.0",
        transport=httpx.MockTransport(handler),
    )


def test_build_reel_payload_requires_https_url():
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


def test_full_publish_flow_waits_for_processing_before_media_publish(monkeypatch):
    from app.settings import settings

    monkeypatch.setattr(settings, "publishing_enabled", True)
    monkeypatch.setattr(settings, "instagram_publishing_enabled", True)
    calls = []

    def handler(request):
        calls.append((request.method, request.url.path))
        if request.method == "GET" and request.url.path.endswith("/me"):
            return httpx.Response(200, json={
                "user_id": "123456",
                "username": "bettercourtside",
                "account_type": "MEDIA_CREATOR",
            })
        if request.method == "POST" and request.url.path.endswith("/123456/media"):
            return httpx.Response(200, json={"id": "container-1"})
        if request.method == "GET" and request.url.path.endswith("/container-1"):
            return httpx.Response(200, json={"id": "container-1", "status_code": "FINISHED"})
        if request.method == "POST" and request.url.path.endswith("/123456/media_publish"):
            return httpx.Response(200, json={"id": "media-1"})
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    rights = [AssetRights("owned", ("instagram_reels",))]
    with make_client(handler) as client:
        result = client.publish_reel(
            InstagramReelMetadata(caption="A tennis story"),
            "https://cdn.example/video.mp4",
            rights_records=rights,
            human_approved=True,
        )

    assert result == {
        "instagram_user_id": "123456",
        "container_id": "container-1",
        "container_status": "FINISHED",
        "media_id": "media-1",
    }
    assert calls[-1] == ("POST", "/v27.0/123456/media_publish")


def test_private_and_local_media_urls_are_rejected():
    assert is_public_https_url("https://cdn.example/video.mp4")
    assert not is_public_https_url("https://localhost/video.mp4")
    assert not is_public_https_url("https://127.0.0.1/video.mp4")
    assert not is_public_https_url("https://192.168.1.5/video.mp4")
