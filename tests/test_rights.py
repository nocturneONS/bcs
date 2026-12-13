from datetime import datetime, timedelta, timezone

import pytest

from core.rights import AssetRights, RightsNotClearedError, assert_asset_publishable


def test_owned_asset_allowed_on_explicit_platform() -> None:
    rights = AssetRights("owned", ("youtube_shorts",))
    assert_asset_publishable(rights, "youtube_shorts")


def test_unknown_asset_is_blocked() -> None:
    rights = AssetRights("unknown", ("youtube_shorts",))
    with pytest.raises(RightsNotClearedError):
        assert_asset_publishable(rights, "youtube_shorts")


def test_platform_not_in_license_is_blocked() -> None:
    rights = AssetRights("licensed", ("instagram_reels",))
    with pytest.raises(RightsNotClearedError):
        assert_asset_publishable(rights, "youtube_shorts")


def test_expired_permission_is_blocked() -> None:
    rights = AssetRights(
        "permission_granted",
        ("youtube_shorts",),
        valid_until=datetime.now(timezone.utc) - timedelta(days=1),
    )
    with pytest.raises(RightsNotClearedError):
        assert_asset_publishable(rights, "youtube_shorts")
