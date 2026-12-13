import csv
import json
from pathlib import Path

from archive_connector.client import _parse_csv_summary
from archive_connector.reader import load_cached_matches
from archive_connector.registry import commercial_provider_approved, load_source_registry


def test_normalized_archive_summary_counts_missing_provenance() -> None:
    payload = (
        "match_date,tour,tournament,source_match_id,source_provider,player_a,player_b,winner,score,stat_aces_a,winner_odds,winner_mto\n"
        "2026-12-01,ATP,Example Open,m1,ATP,Player One,Player Two,Player One,6-4 6-4,9,1.50,0\n"
        "2026-12-02,ATP,Example Open,m2,,Player Three,Player Four,Player Four,4-6 3-6,4,2.10,1\n"
    ).encode()
    summary = _parse_csv_summary("data/archives/atp-2026.csv", payload)

    assert summary.row_count == 2
    assert summary.provider_counts == {"ATP": 1, "(missing)": 1}
    assert summary.missing_provider_rows == 1
    assert summary.date_min.isoformat() == "2026-12-01"
    assert summary.date_max.isoformat() == "2026-12-02"


def test_legacy_archive_summary_recognizes_winner_loser_schema() -> None:
    payload = (
        "tourney_id,tourney_name,surface,tourney_date,match_num,winner_name,loser_name,score,w_ace,l_ace\n"
        "2026-100,Example Open,Hard,20260102,1,Player One,Player Two,6-4 6-4,9,3\n"
    ).encode()
    summary = _parse_csv_summary("archiwum/ATP/2026.csv", payload)

    assert summary.row_count == 1
    assert summary.provider_counts == {"LEGACY_UNATTRIBUTED": 1}
    assert summary.tour_counts == {"ATP": 1}


def test_reader_normalizes_rows_and_excludes_odds_and_mto(tmp_path: Path) -> None:
    relative = "data/archives/atp-2026.csv"
    target = tmp_path / relative
    target.parent.mkdir(parents=True)
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "match_date", "tour", "tournament", "source_match_id", "source_provider",
                "player_a", "player_b", "winner", "score", "sets_a", "sets_b",
                "result_type", "duration", "stat_aces_a", "winner_odds", "loser_mto",
            ],
        )
        writer.writeheader()
        writer.writerow({
            "match_date": "2026-12-01", "tour": "ATP", "tournament": "Example Open",
            "source_match_id": "m1", "source_provider": "ATP", "player_a": "Player One",
            "player_b": "Player Two", "winner": "Player One", "score": "6-4 6-4",
            "sets_a": "2", "sets_b": "0", "result_type": "regular", "duration": "92",
            "stat_aces_a": "9", "winner_odds": "1.50", "loser_mto": "0",
        })
    (tmp_path / "manifest.json").write_text(json.dumps({
        "manifest_version": 1, "repository": "nocturneONS/predyktor", "requested_ref": "main",
        "commit_sha": "a" * 40, "synced_at": "2026-12-13T00:00:00+00:00",
        "files": [{
            "path": relative, "cache_path": relative, "sha256": "0" * 64,
            "size_bytes": 100, "row_count": 1, "columns": [],
        }],
    }), encoding="utf-8")

    matches = load_cached_matches(tmp_path)
    assert len(matches) == 1
    match = matches[0]
    assert match.winner == "Player One"
    assert match.stats == {"stat_aces_a": 9.0}
    assert match.source_provider == "ATP"
    assert match.commercial_publication_allowed is False
    assert match.archive_commit_sha == "a" * 40
    assert match.archive_row_number == 2
    assert not hasattr(match, "winner_odds")
    assert not hasattr(match, "loser_mto")


def test_legacy_reader_keeps_winner_loser_stat_orientation(tmp_path: Path) -> None:
    relative = "archiwum/ATP/2026.csv"
    target = tmp_path / relative
    target.parent.mkdir(parents=True)
    target.write_text(
        "tourney_id,tourney_name,surface,tourney_date,match_num,winner_name,loser_name,score,w_ace,l_ace\n"
        "2026-100,Example Open,Hard,20260102,1,Player One,Player Two,6-4 6-4,9,3\n",
        encoding="utf-8",
    )
    (tmp_path / "manifest.json").write_text(json.dumps({
        "manifest_version": 1, "repository": "nocturneONS/predyktor", "requested_ref": "main",
        "commit_sha": "b" * 40, "synced_at": "2026-12-13T00:00:00+00:00",
        "files": [{"path": relative, "cache_path": relative, "sha256": "0" * 64,
                   "size_bytes": 100, "row_count": 1, "columns": []}],
    }), encoding="utf-8")

    match = load_cached_matches(tmp_path)[0]
    assert match.tour == "ATP"
    assert match.stats == {"aces_winner": 9.0, "aces_loser": 3.0}
    assert match.source_provider == "LEGACY_UNATTRIBUTED"
    assert match.source_rights_status == "provenance_incomplete"


def test_registry_blocks_every_unreviewed_provider() -> None:
    registry = load_source_registry()
    assert commercial_provider_approved("ATP", registry) is False
    assert commercial_provider_approved("TDI", registry) is False
    assert commercial_provider_approved("TNS", registry) is False
    assert commercial_provider_approved("LEGACY_UNATTRIBUTED", registry) is False
    assert commercial_provider_approved("UNKNOWN", registry) is False
