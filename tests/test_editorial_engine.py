from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from editorial.drafting import build_editorial_draft
from editorial.models import EditorialDraftRequest, EvidenceFact, EvidenceSource, IdeaScores
from editorial.scoring import score_idea
from editorial.validation import AssetRightsInput, evaluate_publish_gate


def sample_request() -> EditorialDraftRequest:
    return EditorialDraftRequest(
        topic="A closer look at clay-court dominance",
        pillar="the_numbers",
        angle="What the surface data can — and cannot — tell us.",
        sources=[
            EvidenceSource(
                id="s1",
                title="Official player statistics",
                publisher="Example Tennis Federation",
                url="https://example.com/stats",
                source_type="official",
            )
        ],
        facts=[
            EvidenceFact(
                id="f1",
                statement="Player A won 72 percent of the recorded clay-court matches.",
                source_ids=["s1"],
            )
        ],
    )


def test_draft_is_traceable_and_waits_for_human_review() -> None:
    draft = build_editorial_draft(sample_request())

    assert draft.editorial_status == "needs_human_review"
    assert draft.fact_check_status == "pending_human_fact_check"
    assert draft.approval_status == "not_approved"
    assert draft.publish_status == "not_queued"
    evidence_beats = [beat for beat in draft.beats if beat.role == "evidence"]
    assert evidence_beats[0].fact_ids == ["f1"]
    assert evidence_beats[0].source_ids == ["s1"]
    assert "72 percent" in draft.voiceover
    assert len(draft.platform_variants) == 2


def test_unknown_source_reference_is_rejected() -> None:
    payload = sample_request().model_dump()
    payload["facts"][0]["source_ids"] = ["missing-source"]
    with pytest.raises(ValidationError, match="unknown source IDs"):
        EditorialDraftRequest.model_validate(payload)


def test_effort_lowers_idea_score() -> None:
    easy = IdeaScores(
        novelty=4, relevance=4, emotion=4, visual_potential=4, production_effort=1
    )
    hard = easy.model_copy(update={"production_effort": 5})
    assert score_idea(easy) > score_idea(hard)


def test_publish_gate_fails_closed_without_assets_and_reviews() -> None:
    draft = build_editorial_draft(sample_request())
    report = evaluate_publish_gate(draft, [], publishing_enabled=False)
    gate = report.platform_gates[0]

    assert gate.ready_for_publication is False
    assert "no_media_assets_attached" in gate.blocking_reasons
    assert "human_fact_check_not_completed" in gate.blocking_reasons
    assert "global_publishing_disabled" in gate.blocking_reasons


def test_publish_gate_passes_only_when_every_gate_is_enabled() -> None:
    draft = build_editorial_draft(sample_request())
    asset = AssetRightsInput(
        asset_id="owned-graphic-1",
        rights_status="owned",
        permitted_platforms=["instagram_reels", "youtube_shorts"],
        proof_reference="internal:created-in-house",
        valid_until=datetime.now(UTC) + timedelta(days=30),
    )
    report = evaluate_publish_gate(
        draft,
        [asset],
        fact_check_completed=True,
        human_approved=True,
        publishing_enabled=True,
        platform_settings={"instagram_reels": True, "youtube_shorts": True},
    )

    assert all(gate.ready_for_publication for gate in report.platform_gates)


def test_cleared_asset_requires_proof_reference() -> None:
    with pytest.raises(ValidationError, match="proof_reference"):
        AssetRightsInput(asset_id="clip-1", rights_status="licensed")
