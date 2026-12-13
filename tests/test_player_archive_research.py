from datetime import date

from archive_connector.models import NormalizedMatch, PlayerMatchSnapshot
from archive_connector.player_research import build_player_archive_research


def _match(*, year: int, tournament: str, score: str, winner: str, row: int,
           a_stats: dict[str, float], b_stats: dict[str, float]) -> NormalizedMatch:
    return NormalizedMatch(
        match_date=date(year, 6, row if row < 29 else 28),
        tour="ATP",
        tournament=tournament,
        surface="Clay",
        player_a="Matteo Berrettini",
        player_b="Opponent",
        player_a_data=PlayerMatchSnapshot(name="Matteo Berrettini", archive_player_id="BK40"),
        player_b_data=PlayerMatchSnapshot(name="Opponent"),
        winner=winner,
        score=score,
        duration_minutes=120,
        match_metadata={"round": "R32"},
        player_a_stats=a_stats,
        player_b_stats=b_stats,
        source_provider="LEGACY_UNATTRIBUTED",
        source_rights_status="provenance_incomplete",
        commercial_publication_allowed=False,
        archive_repository="nocturneONS/predyktor",
        archive_commit_sha="a" * 40,
        archive_file=f"archiwum/ATP/{year}.csv",
        archive_row_number=row,
    )


def test_player_research_builds_year_comparison_and_provenance() -> None:
    matches = [
        _match(
            year=2021, tournament="Roland Garros", score="6-4 6-4",
            winner="Matteo Berrettini", row=2,
            a_stats={"aces": 12, "service_points_played": 50, "first_serves_in": 30,
                     "first_serve_points_won": 24, "second_serve_points_won": 10},
            b_stats={"aces": 3},
        ),
        _match(
            year=2026, tournament="Roland Garros", score="6-3 6-4",
            winner="Opponent", row=3,
            a_stats={"aces": 8, "service_points_played": 40, "first_serves_in": 20,
                     "first_serve_points_won": 14, "second_serve_points_won": 10},
            b_stats={"aces": 4},
        ),
        _match(
            year=2026, tournament="Wimbledon", score="6-4 6-4",
            winner="Matteo Berrettini", row=4,
            a_stats={"aces": 20},
            b_stats={"aces": 5},
        ),
    ]

    report = build_player_archive_research(
        matches,
        player_name="Matteo Berrettini",
        tournament="Roland Garros",
        years=[2021, 2026],
    )

    assert report["match_count"] == 2
    assert report["year_summaries"]["2021"]["wins"] == 1
    assert report["year_summaries"]["2021"]["aces"] == 12
    assert report["year_summaries"]["2026"]["losses"] == 1
    assert report["year_summaries"]["2026"]["aces"] == 8
    assert report["matches"][0]["source"]["row"] == 2
    assert report["rights"]["commercial_publication_allowed"] is False
    assert report["review"]["script_generation_allowed"] is False
    assert all(fact["verification_status"] == "archive_derived_unverified"
               for fact in report["candidate_facts"])


def test_player_research_excludes_walkovers_from_performance_totals() -> None:
    walkover = _match(
        year=2026, tournament="Roland Garros", score="W/O",
        winner="Matteo Berrettini", row=2, a_stats={"aces": 99}, b_stats={},
    )
    report = build_player_archive_research([walkover], player_name="Matteo Berrettini")
    assert report["match_count"] == 1
    assert report["overall_summary"]["matches"] == 0
    assert report["overall_summary"]["aces"] is None

def test_sparse_stats_do_not_mix_unpaired_ratio_denominators() -> None:
    report = build_player_archive_research(
        [
            _match(
                year=2026, tournament="Roland Garros", score="6-4 6-4",
                winner="Matteo Berrettini", row=2,
                a_stats={"service_points_played": 100},
                b_stats={},
            ),
            _match(
                year=2026, tournament="Roland Garros", score="6-4 6-4",
                winner="Matteo Berrettini", row=3,
                a_stats={"first_serves_in": 60},
                b_stats={},
            ),
        ],
        player_name="Matteo Berrettini",
        tournament="Roland Garros",
        years=[2026],
    )

    summary = report["year_summaries"]["2026"]
    assert summary["first_serve_in_pct"] is None
    assert summary["stat_coverage"].get("first_serve_in_pct", 0) == 0
