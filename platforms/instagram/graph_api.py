"""Direct Instagram Login API client for Reels publishing.

The API client is intentionally fail-closed. Publishing requires two disabled-by-default
feature flags, explicit human approval, and an asset-rights record for Instagram Reels.
"""

import ipaddress
import re
import time
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.settings import settings
from core.rights import AssetRights, assert_assets_publishable
from platforms.instagram.reels import InstagramReelMetadata, build_reel_payload


class InstagramGraphAPIError(RuntimeError):
    def __init__(self, message: str, *, status_code: int, error_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code


class InstagramGraphClient:
    def __init__(
        self,
        *,
        access_token: str | None = None,
        instagram_user_id: str | None = None,
        api_version: str | None = None,
        timeout_seconds: float | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        token = (access_token if access_token is not None else settings.instagram_access_token).strip()
        user_id = (
            instagram_user_id if instagram_user_id is not None else settings.instagram_user_id
        ).strip()
        version = api_version or settings.instagram_graph_api_version
        if not token:
            raise RuntimeError("Instagram access token is not configured.")
        if not user_id:
            raise RuntimeError("Instagram user ID is not configured.")
        if not re.fullmatch(r"v\d+\.\d+", version):
            raise ValueError("Instagram Graph API version must have the form vNN.N.")
        self.instagram_user_id = user_id
        self.api_version = version
        self._client = httpx.Client(
            base_url=f"https://graph.instagram.com/{version}/",
            headers={"Authorization": f"Bearer {token}"},
            timeout=timeout_seconds or settings.instagram_request_timeout_seconds,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "InstagramGraphClient":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, object] | None = None,
        data: dict[str, object] | None = None,
    ) -> dict[str, Any]:
        response = self._client.request(
            method,
            path.lstrip("/"),
            params=params,
            data=data,
        )
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        has_api_error = isinstance(payload, dict) and "error" in payload
        if not response.is_success or has_api_error:
            error = payload.get("error", {}) if isinstance(payload, dict) else {}
            message = error.get("message", "Instagram Graph API request failed.")
            error_code = error.get("code")
            raise InstagramGraphAPIError(
                str(message),
                status_code=response.status_code,
                error_code=int(error_code) if error_code is not None else None,
            )
        if not isinstance(payload, dict):
            raise InstagramGraphAPIError(
                "Instagram Graph API returned an unexpected response.",
                status_code=response.status_code,
            )
        return payload

    def verify_account(self) -> dict[str, str]:
        """Verify the token resolves to the configured professional Instagram account."""
        result = self._request("GET", "me", params={"fields": "user_id,username,account_type"})
        returned_id = str(result.get("user_id") or result.get("id") or "")
        if returned_id != self.instagram_user_id:
            raise RuntimeError(
                "Instagram token resolves to a different account than INSTAGRAM_USER_ID. "
                "Refusing to continue."
            )
        account_type = str(result.get("account_type") or "").upper()
        if account_type and account_type not in {"BUSINESS", "MEDIA_CREATOR", "CREATOR"}:
            raise RuntimeError(
                f"Instagram account type {account_type!r} is not a supported professional account."
            )
        return {
            "user_id": returned_id,
            "username": str(result.get("username", "")),
            "account_type": account_type,
        }

    def create_reel_container(
        self,
        metadata: InstagramReelMetadata,
        video_url: str,
    ) -> str:
        if not is_public_https_url(video_url):
            raise ValueError(
                "Instagram requires a publicly reachable HTTPS video URL; local/private URLs are rejected."
            )
        payload = build_reel_payload(metadata, video_url)
        result = self._request(
            "POST",
            f"{self.instagram_user_id}/media",
            data=payload,
        )
        container_id = result.get("id")
        if not container_id:
            raise RuntimeError("Instagram did not return a Reel container ID.")
        return str(container_id)

    def get_container_status(self, container_id: str) -> dict[str, str]:
        result = self._request(
            "GET",
            container_id,
            params={"fields": "id,status_code,status"},
        )
        return {
            "id": str(result.get("id", container_id)),
            "status_code": str(result.get("status_code", "UNKNOWN")).upper(),
            "status": str(result.get("status", "")),
        }

    def wait_for_container(
        self,
        container_id: str,
        *,
        timeout_seconds: int | None = None,
        poll_interval_seconds: float | None = None,
    ) -> dict[str, str]:
        timeout = timeout_seconds or settings.instagram_processing_timeout_seconds
        interval = poll_interval_seconds or settings.instagram_poll_interval_seconds
        deadline = time.monotonic() + timeout
        while True:
            status = self.get_container_status(container_id)
            if status["status_code"] == "FINISHED":
                return status
            if status["status_code"] in {"ERROR", "EXPIRED"}:
                detail = status["status"] or status["status_code"]
                raise RuntimeError(f"Instagram Reel container is not publishable: {detail}")
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    f"Instagram Reel container {container_id} did not finish processing in time."
                )
            time.sleep(interval)

    def _publish_container(self, container_id: str) -> str:
        result = self._request(
            "POST",
            f"{self.instagram_user_id}/media_publish",
            data={"creation_id": container_id},
        )
        media_id = result.get("id")
        if not media_id:
            raise RuntimeError("Instagram did not return a published media ID.")
        return str(media_id)

    def publish_reel(
        self,
        metadata: InstagramReelMetadata,
        video_url: str,
        *,
        rights_records: list[AssetRights],
        human_approved: bool,
    ) -> dict[str, str]:
        """Create, process, and publish one Reel after every safety gate passes."""
        if not settings.publishing_enabled or not settings.instagram_publishing_enabled:
            raise RuntimeError(
                "Instagram publishing is disabled. Both PUBLISHING_ENABLED and "
                "INSTAGRAM_PUBLISHING_ENABLED must be true."
            )
        if not human_approved:
            raise PermissionError("Human approval is required before Instagram publication.")
        assert_assets_publishable(rights_records, "instagram_reels")
        self.verify_account()
        container_id = self.create_reel_container(metadata, video_url)
        status = self.wait_for_container(container_id)
        media_id = self._publish_container(container_id)
        return {
            "instagram_user_id": self.instagram_user_id,
            "container_id": container_id,
            "container_status": status["status_code"],
            "media_id": media_id,
        }


def is_public_https_url(value: str) -> bool:
    """Reject non-HTTPS, localhost, local-network and credential-bearing media URLs."""
    try:
        parsed = urlsplit(value)
        host = (parsed.hostname or "").rstrip(".").lower()
        if (
            parsed.scheme != "https"
            or not host
            or parsed.username
            or parsed.password
            or host == "localhost"
            or host.endswith((".localhost", ".local"))
            or "." not in host
        ):
            return False
        try:
            return ipaddress.ip_address(host).is_global
        except ValueError:
            return True
    except ValueError:
        return False
