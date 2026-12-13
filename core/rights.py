from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable


class RightsNotClearedError(PermissionError):
    """Raised when an asset is not cleared for the requested platform."""


@dataclass(frozen=True)
class AssetRights:
    rights_status: str
    permitted_platforms: tuple[str, ...]
    valid_until: datetime | None = None
    proof_reference: str | None = None


APPROVED_STATUSES = {"owned", "licensed", "permission_granted", "public_domain"}


def assert_asset_publishable(
    rights: AssetRights,
    platform: str,
    *,
    now: datetime | None = None,
) -> None:
    """Fail closed: unknown, expired, or platform-unapproved assets cannot be published."""
    if rights.rights_status not in APPROVED_STATUSES:
        raise RightsNotClearedError(
            f"Asset rights status {rights.rights_status!r} is not approved."
        )

    if platform not in rights.permitted_platforms:
        raise RightsNotClearedError(
            f"Asset is not cleared for platform {platform!r}."
        )

    current_time = now or datetime.now(timezone.utc)
    if rights.valid_until is not None:
        expiry = rights.valid_until
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        if expiry <= current_time:
            raise RightsNotClearedError("Asset permission has expired.")


def assert_assets_publishable(
    rights_records: Iterable[AssetRights],
    platform: str,
) -> None:
    records = list(rights_records)
    if not records:
        raise RightsNotClearedError("No rights records were supplied for this content.")

    for record in records:
        assert_asset_publishable(record, platform)
