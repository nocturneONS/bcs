import csv
import json
from pathlib import Path

from archive_connector.analytics import build_player_profiles
from archive_connector.client import _parse_csv_summary
from archive_connector.reader import load_cached_matches
from archive_connector.registry import commercial_provider_approved, load_source_registry


def _write_manifest(tmp_path: Path, relative: str, sha: str = "a" * 40) -> None:
    (tmp_path / "manifest.json").write_text(json.dumps({
        "manifest_version": 2, "repository": "nocturneONS/predyktor", "requested_ref": "main",
        "commit_sha": sha, "synced_at": "2026-12-13T00:00:00+00:00",
        "files": [{
            "path": relative, "cache_path": relative, "sha256": "0" * 64,
            "size_bytes": 100, "row_count": 1, "columns": [],
        }],
    }), encoding="utf-8")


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
    assert summary.stat_coverage_pct["stat_aces_a"] == 100.0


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
    _write_manifest(tmp_path, relative)

    matches = load_cached_matches(tmp_path)
    assert len(matches) == 1
    match = matches[0]
    assert match.winner == "Player One"
    assert match.stats == {"stat_aces_a": 9.0}
    assert match.player_a_stats == {"aces": 9.0}
    assert match.source_provider == "ATP"
    assert match.commercial_publication_allowed is False
    assert match.archive_commit_sha == "a" * 40
    assert match.archive_row_number == 2
    assert not hasattr(match, "winner_odds")
    assert not hasattr(match, "loser_mto")


def test_legacy_reader_preserves_profile_and_serve_statistics(tmp_path: Path) -> None:
    relative = "archiwum/ATP/2025.csv"
    target = tmp_path / relative
    target.parent.mkdir(parents=True)
    target.write_text(
        "tourney_id,tourney_name,surface,draw_size,tourney_level,indoor,tourney_date,match_num,"
        "winner_id,winner_seed,winner_entry,winner_name,winner_hand,winner_ht,winner_ioc,winner_age,"
        "winner_rank,winner_rank_points,loser_id,loser_seed,loser_entry,loser_name,loser_hand,"
        "loser_ht,loser_ioc,loser_age,loser_rank,loser_rank_points,score,best_of,round,minutes,"
        "w_ace,w_df,w_svpt,w_1stIn,w_1stWon,w_2ndWon,w_SvGms,w_bpSaved,w_bpFaced,"
        "l_ace,l_df,l_svpt,l_1stIn,l_1stWon,l_2ndWon,l_SvGms,l_bpSaved,l_bpFaced\n"
        "2025-100,Example Open,Hard,32,A,O,20250102,1,PLAYER1,1,,Player One,R,185,USA,25.5,"
        "10,3500,PLAYER2,,,Player Two,L,190,ESP,27.5,20,1800,6-4 6-4,3,R32,92,"
        "8,2,50,30,21,12,10,3,5,4,4,48,28,18,8,9,2,4\n",
        encoding="utf-8",
    )
    _write_manifest(tmp_path, relative, "b" * 40)

    match = load_cached_matches(tmp_path)[0]
    assert match.tour == "ATP"
    assert match.player_a_data.archive_player_id == "PLAYER1"
    assert match.player_a_data.country_code == "USA"
    assert match.player_a_data.handedness == "R"
    assert match.player_a_data.height_cm == 185
    assert match.player_a_data.ranking == 10
    assert match.player_a_data.ranking_points == 3500
    assert match.match_metadata["round"] == "R32"
    assert match.match_metadata["draw_size"] == 32
    assert match.player_a_stats["aces"] == 8
    assert match.player_a_stats["first_serve_in_pct"] == 60.0
    assert match.player_a_stats["first_serve_points_won_pct"] == 70.0
    assert match.player_a_stats["second_serve_points_won_pct"] == 60.0
    assert match.player_a_stats["service_points_won_pct"] == 66.0
    assert match.player_a_stats["break_points_saved_pct"] == 60.0
    assert match.player_b_stats["aces"] == 4
    assert match.source_provider == "LEGACY_UNATTRIBUTED"
    assert match.source_rights_status == "provenance_incomplete"


def test_player_profiles_aggregate_form_surfaces_and_seasons(tmp_path: Path) -> None:
    relative = "archiwum/ATP/2025.csv"
    target = tmp_path / relative
    target.parent.mkdir(parents=True)
    target.write_text(
        "tourney_id,tourney_name,surface,tourney_date,match_num,winner_id,winner_name,winner_rank,"
        "loser_id,loser_name,loser_rank,score,minutes,w_ace,w_df,w_svpt,w_1stIn,w_1stWon,"
        "w_2ndWon,w_SvGms,w_bpSaved,w_bpFaced,l_ace,l_df,l_svpt,l_1stIn,l_1stWon,"
        "l_2ndWon,l_SvGms,l_bpSaved,l_bpFaced\n"
        "2025-100,First Open,Hard,20250102,1,P1,Player One,10,P2,Player Two,20,6-4 6-4,90,"
        "8,2,50,30,21,12,10,3,5,4,4,48,28,18,8,9,2,4\n"
        "2025-101,Second Open,Clay,20250202,2,P2,Player Two,18,P1,Player One,12,4-6 6-3 6-4,120,"
        "5,3,60,35,22,12,12,4,7,7,5,62,38,25,10,11,3,6\n",
        encoding="utf-8",
    )
    _write_manifest(tmp_path, relative)
    profiles = build_player_profiles(load_cached_matches(tmp_path))
    player_one = next(profile for profile in profiles if profile.archive_player_id == "P1")

    assert player_one.match_count == 2
    assert player_one.wins == 1
    assert player_one.losses == 1
    assert player_one.win_percentage == 50.0
    assert player_one.surface_records["Hard"]["wins"] == 1
    assert player_one.surface_records["Clay"]["losses"] == 1
    assert set(player_one.season_records) == {"2025"}
    assert player_one.metrics["aces_per_match"] == 7.5
    assert player_one.metrics["first_serve_in_pct"] == 60.71
    assert player_one.metrics["first_serve_points_won_pct"] == 67.65
    assert player_one.metrics["second_serve_points_won_pct"] == 50.0
    # Legacy data has service games played, but not service games won.
    # Do not publish a false 0% ratio when the numerator is unavailable.
    assert "service_games_won_pct" not in player_one.metrics
    assert "service_games_won_pct" not in player_one.season_metrics["2025"]
    assert player_one.surface_metrics["Hard"]["first_serve_points_won_pct"] == 70.0
    assert player_one.surface_metrics["Clay"]["first_serve_points_won_pct"] == 65.79
    assert player_one.season_metrics["2025"]["aces_per_match"] == 7.5
    assert player_one.latest_ranking == 12
    assert player_one.form_last_10 == ["L", "W"]
    assert player_one.commercial_publication_allowed is False


def test_registry_blocks_every_unreviewed_provider() -> None:
    registry = load_source_registry()
    assert commercial_provider_approved("ATP", registry) is False
    assert commercial_provider_approved("TDI", registry) is False
    assert commercial_provider_approved("TNS", registry) is False
    assert commercial_provider_approved("LEGACY_UNATTRIBUTED", registry) is False
    assert commercial_provider_approved("UNKNOWN", registry) is False


def test_normalized_stats_map_advanced_serve_and_return_metrics() -> None:
    from archive_connector.reader import _normalized_stats

    stats = _normalized_stats(
        {
            "stat_aces_a": "10",
            "stat_dblflt_a": "2",
            "stat_totservplayed_a": "55",
            "stat_ptsplayed1stserv_a": "35",
            "stat_ptswon1stserv_a": "25",
            "stat_ptstotwonserv_a": "40",
            "stat_servgamesplayed_a": "10",
            "stat_service_games_won_a": "9",
            "stat_return_games_played_a": "11",
            "stat_return_games_won_a": "4",
            "stat_breakptsplayed_a": "8",
            "stat_breakptsconv_a": "3",
            "stat_advanced_shot_stats_winners_total_a": "22",
            "stat_advanced_shot_stats_unforced_errors_total_a": "14",
        },
        "a",
    )

    assert stats["second_serve_points_won"] == 15
    assert stats["first_serve_in_pct"] == 63.64
    assert stats["first_serve_points_won_pct"] == 71.43
    assert stats["second_serve_points_won_pct"] == 75.0
    assert stats["service_points_won_pct"] == 72.73
    assert stats["service_games_won_pct"] == 90.0
    assert stats["return_games_won_pct"] == 36.36
    assert stats["winners"] == 22
    assert stats["unforced_errors"] == 14


def test_normalized_wta_advanced_stats_are_preserved_for_profiles() -> None:
    from archive_connector.reader import _normalized_stats

    stats = _normalized_stats(
        {
            "stat_breakptsconv_a": "4",
            "stat_advanced_return_stats_return_winners_a": "6",
            "stat_advanced_rally_stats_average_rally_length_a": "5.1",
            "stat_advanced_rally_stats_longest_rally_a": "29",
            "stat_advanced_net_play_stats_net_approaches_a": "18",
            "stat_advanced_net_play_stats_net_approaches_successful_a": "12",
            "stat_advanced_net_play_stats_net_success_rate_a": "66.7",
            "stat_advanced_rally_stats_points_won0_to4_shots_win_percentage_a": "58",
            "stat_advanced_shot_stats_winners_backhand_a": "3",
            "stat_advanced_shot_stats_unforced_errors_forehand_a": "7",
        },
        "a",
    )

    assert stats["break_points_won"] == 4
    assert stats["return_winners"] == 6
    assert stats["average_rally_length"] == 5.1
    assert stats["longest_rally"] == 29
    assert stats["net_approaches"] == 18
    assert stats["successful_net_approaches"] == 12
    assert stats["net_success_rate_pct"] == 66.7
    assert stats["rally_0_4_shots_win_pct"] == 58
    assert stats["winners_backhand"] == 3
    assert stats["unforced_errors_forehand"] == 7



def test_source_registry_fallbacks_to_repository_root(monkeypatch, tmp_path: Path) -> None:
    import archive_connector.registry as registry_module

    config_dir = tmp_path / "config"
    config_dir.mkdir()
    registry_file = config_dir / "source_registry.json"
    registry_file.write_text(json.dumps({
        "registry_version": 1,
        "providers": {"UNKNOWN": {"rights_status": "unknown"}},
    }), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        registry_module,
        "DEFAULT_REGISTRY_CANDIDATES",
        (tmp_path / "missing.json", tmp_path / "other.json", config_dir / "source_registry.json"),
    )

    assert registry_module.load_source_registry()["providers"]["UNKNOWN"]["rights_status"] == "unknown"
