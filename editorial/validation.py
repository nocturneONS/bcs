from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from core.rights import APPROVED_STATUSES, AssetRights, RightsNotClearedError, assert_asset_publishable
from editorial.models import EditorialDraft, Platform


RightsStatus = Literal[
    "unknown", "owned", "licensed", "permission_granted", "public_domain", "rejected"
]


class AssetRightsInput(BaseModel):
    asset_id: str = Field(min_length=1, max_length=100)
    rights_status: RightsStatus
    permitted_platforms: list[Platform] = Field(default_factory=list)
    valid_until: datetime | None = None
    proof_reference: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_proof_for_cleared_assets(self) -> "AssetRightsInput":
        if self.rights_status in APPROVED_STATUSES and not self.proof_reference:
            raise ValueError("Cleared media assets must include a proof_reference.")
        return self

    def to_domain(self) -> AssetRights:
        return AssetRights(
            rights_status=self.rights_status,
            permitted_platforms=tuple(self.permitted_platforms),
            valid_until=self.valid_until,
            proof_reference=self.proof_reference,
        )


class PlatformPublishGate(BaseModel):
    platform: Platform
    rights_passed: bool
    human_approved: bool
    publisher_enabled: bool
    ready_for_publication: bool
    blocking_reasons: list[str] = Field(default_factory=list)


class PublishGateReport(BaseModel):
    source_linkage_passed: bool
    fact_check_completed: bool
    human_approved: bool
    global_publishing_enabled: bool
    platform_gates: list[PlatformPublishGate]


def evaluate_publish_gate(
    draft: EditorialDraft,
    assets: list[AssetRightsInput],
    *,
    fact_check_completed: bool = False,
    human_approved: bool = False,
    publishing_enabled: bool = False,
    platform_settings: dict[str, bool] | None = None,
    now: datetime | None = None,
) -> PublishGateReport:
    """Evaluate every publication prerequisite without publishing anything."""
    platform_settings = platform_settings or {}
    source_ids = {source.id for source in draft.sources}
    source_linkage_passed = bool(draft.facts) and all(
        bool(fact.source_ids) and set(fact.source_ids).issubset(source_ids)
        for fact in draft.facts
    )
    checked_at = now or datetime.now(UTC)
    gates: list[PlatformPublishGate] = []

    for variant in draft.platform_variants:
        platform = variant.platform
        reasons: list[str] = []
        rights_passed = False
        if not assets:
            reasons.append("no_media_assets_attached")
        else:
            try:
                for asset in assets:
                    assert_asset_publishable(asset.to_domain(), platform, now=checked_at)
                rights_passed = True
            except RightsNotClearedError as exc:
                reasons.append(f"media_rights_blocked: {exc}")

        if not source_linkage_passed:
            reasons.append("source_linkage_incomplete")
        if not fact_check_completed:
            reasons.append("human_fact_check_not_completed")
        if not human_approved:
            reasons.append("human_approval_missing")
        publisher_enabled = publishing_enabled and platform_settings.get(platform, False)
        if not publishing_enabled:
            reasons.append("global_publishing_disabled")
        elif not platform_settings.get(platform, False):
            reasons.append("platform_publishing_disabled")

        ready = (
            rights_passed
            and source_linkage_passed
            and fact_check_completed
            and human_approved
            and publisher_enabled
        )
        gates.append(
            PlatformPublishGate(
                platform=platform,
                rights_passed=rights_passed,
                human_approved=human_approved,
                publisher_enabled=publisher_enabled,
                ready_for_publication=ready,
                blocking_reasons=reasons,
            )
        )

    return PublishGateReport(
        source_linkage_passed=source_linkage_passed,
        fact_check_completed=fact_check_completed,
        human_approved=human_approved,
        global_publishing_enabled=publishing_enabled,
        platform_gates=gates,
    )
