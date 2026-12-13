"""Player-focused research from cached PREDYKTOR annual match archives.

This module produces internal research candidates with row-level provenance.
It never treats archive availability as permission for commercial publication.
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from typing import Any

from archive_connector.models import NormalizedMatch


def _normalize(value: str) -> str:
    raw = unicodedata.normalize("NFKD", value or "")
    raw = "".join(char for char in raw if not unicodedata.combining(char)).casefold()
    raw = raw.translate(str.maketrans({"ł": "l", "ø": "o", "đ": "d", "ß": "ss"}))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", raw).split())


def _player_side(match: NormalizedMatch, player_name: str) -> str | None:
    target = _normalize(player_name)
    a, b = _normalize(match.player_a), _normalize(match.player_b)
    if a == target and b != target:
        return "a"
    if b == target and a != target:
        return "b"
    return None


def _player_stats(match: NormalizedMatch, side: str) -> dict[str, float]:
    if side == "a":
        return match.player_a_stats or (
            match.player_a_data.stats if match.player_a_data else {}
        )
    return match.player_b_stats or (
        match.player_b_data.stats if match.player_b_data else {}
    )


def _opponent(match: NormalizedMatch, side: str) -> str:
    return match.player_b if side == "a" else match.player_a


def _played(match: NormalizedMatch) -> bool:
    score = (match.score or "").upper()
    return match.result_type not in {"walkover", "w_o", "wo"} and "W/O" not in score and "WO" != score.strip()


def _won(match: NormalizedMatch, player_name: str) -> bool:
    return _normalize(match.winner) == _normalize(player_name)


def _ratio(numerator: float, denominator: float) -> float | None:
    return round(numerator / denominator * 100, 2) if denominator > 0 else None


def _source_record(match: NormalizedMatch) -> dict[str, Any]:
    return {
        "repository": match.archive_repository,
        "commit_sha": match.archive_commit_sha,
        "file": match.archive_file,
        "row": match.archive_row_number,
        "provider": match.source_provider,
        "rights_status": match.source_rights_status,
        "commercial_publication_allowed": match.commercial_publication_allowed,
        "source_match_id": match.source_match_id or None,
    }


def _aggregate(player_name: str, matches: list[tuple[NormalizedMatch, str]]) -> dict[str, Any]:
    played = [(match, side) for match, side in matches if _played(match)]
    wins = sum(_won(match, player_name) for match, _ in played)
    totals: dict[str, float] = defaultdict(float)
    available: dict[str, int] = defaultdict(int)
    durations = []

    # Keep ratio numerators and denominators paired within the same match.
    # This prevents sparse feeds from combining unrelated subsets of matches.
    first_serve_in_attempts = first_serve_in_points = 0.0
    first_serve_won_points = first_serve_won_attempts = 0.0
    second_serve_won_points = second_serve_attempts = 0.0
    break_points_saved = break_points_faced = 0.0

    for match, side in played:
        stats = _player_stats(match, side)
        for key in ("aces", "double_faults"):
            if key in stats:
                totals[key] += stats[key]
                available[key] += 1

        service_points = stats.get("service_points_played")
        first_in = stats.get("first_serves_in")
        first_won = stats.get("first_serve_points_won")
        second_won = stats.get("second_serve_points_won")
        if service_points is not None and first_in is not None and service_points >= first_in:
            first_serve_in_attempts += first_in
            first_serve_in_points += service_points
            available["first_serve_in_pct"] += 1
            second_attempts = service_points - first_in
            if second_won is not None:
                second_serve_won_points += second_won
                second_serve_attempts += second_attempts
                available["second_serve_points_won_pct"] += 1
        if first_in is not None and first_won is not None:
            first_serve_won_points += first_won
            first_serve_won_attempts += first_in
            available["first_serve_points_won_pct"] += 1

        saved = stats.get("break_points_saved")
        faced = stats.get("break_points_faced")
        if saved is not None and faced is not None:
            break_points_saved += saved
            break_points_faced += faced
            available["break_points_saved_pct"] += 1

        if match.duration_minutes is not None:
            durations.append(match.duration_minutes)

    return {
        "matches": len(played),
        "wins": wins,
        "losses": len(played) - wins,
        "win_percentage": _ratio(wins, len(played)),
        "aces": int(totals["aces"]) if available["aces"] else None,
        "aces_matches_covered": available["aces"],
        "double_faults": int(totals["double_faults"]) if available["double_faults"] else None,
        "double_faults_matches_covered": available["double_faults"],
        "average_duration_minutes": round(sum(durations) / len(durations), 1) if durations else None,
        "first_serve_in_pct": _ratio(first_serve_in_attempts, first_serve_in_points),
        "first_serve_points_won_pct": _ratio(
            first_serve_won_points, first_serve_won_attempts
        ),
        "second_serve_points_won_pct": _ratio(
            second_serve_won_points, second_serve_attempts
        ),
        "break_points_saved_pct": _ratio(break_points_saved, break_points_faced),
        "stat_coverage": dict(sorted(available.items())),
    }

def build_player_archive_research(
    matches: list[NormalizedMatch],
    *,
    player_name: str,
    tournament: str | None = None,
    years: list[int] | None = None,
    match_limit: int = 30,
) -> dict[str, Any]:
    """Build a bounded player dossier and candidate stats with row-level evidence."""
    if len(player_name.strip()) < 2:
        raise ValueError("player_name must contain at least two characters")
    if not 1 <= match_limit <= 100:
        raise ValueError("match_limit must be between 1 and 100")
    target_tournament = _normalize(tournament or "")
    selected: list[tuple[NormalizedMatch, str]] = []
    for match in matches:
        side = _player_side(match, player_name)
        if side is None:
            continue
        if target_tournament and target_tournament not in _normalize(match.tournament):
            continue
        if years and match.match_date.year not in set(years):
            continue
        selected.append((match, side))

    selected.sort(key=lambda item: (item[0].match_date, item[0].archive_file, item[0].archive_row_number))
    if not selected:
        return {
            "player": player_name,
            "tournament_filter": tournament,
            "years_filter": sorted(set(years or [])),
            "match_count": 0,
            "matches": [],
            "year_summaries": {},
            "candidate_facts": [],
            "rights": {"status": "not_assessed", "commercial_publication_allowed": False},
            "warning": "No exact player matches found in the selected archive scope.",
        }

    by_year: dict[str, list[tuple[NormalizedMatch, str]]] = defaultdict(list)
    for item in selected:
        by_year[str(item[0].match_date.year)].append(item)

    match_rows = []
    for match, side in selected[-match_limit:]:
        stats = _player_stats(match, side)
        match_rows.append({
            "date": match.match_date.isoformat(),
            "tournament": match.tournament,
            "surface": match.surface or None,
            "round": match.match_metadata.get("round"),
            "opponent": _opponent(match, side),
            "result": "W" if _won(match, player_name) else "L",
            "score": match.score,
            "duration_minutes": match.duration_minutes,
            "aces": stats.get("aces"),
            "double_faults": stats.get("double_faults"),
            "first_serve_in_pct": stats.get("first_serve_in_pct"),
            "first_serve_points_won_pct": stats.get("first_serve_points_won_pct"),
            "second_serve_points_won_pct": stats.get("second_serve_points_won_pct"),
            "source": _source_record(match),
        })

    summaries = {
        year: _aggregate(player_name, rows)
        for year, rows in sorted(by_year.items())
    }
    overall = _aggregate(player_name, selected)
    candidate_facts = []
    for year, summary in summaries.items():
        evidence = [
            _source_record(match)
            for match, _ in by_year[year]
            if _played(match)
        ]
        for metric, label, unit in (
            ("aces", "aces", "aces"),
            ("win_percentage", "match win rate", "%"),
            ("first_serve_points_won_pct", "points won behind first serve", "%"),
            ("second_serve_points_won_pct", "points won behind second serve", "%"),
        ):
            value = summary.get(metric)
            if value is None:
                continue
            candidate_facts.append({
                "id": f"{year}-{metric}",
                "claim": f"{player_name}: {value}{' ' if unit == '%' else ' ' + unit} in {year}",
                "metric": metric,
                "value": value,
                "year": int(year),
                "sample_matches": summary["matches"],
                "evidence": evidence,
                "verification_status": "archive_derived_unverified",
                "publication_status": "blocked_pending_source_rights_review",
            })

    sources = [match[0] for match in selected]
    all_commercial = all(m.commercial_publication_allowed for m in sources)
    rights_statuses = sorted({m.source_rights_status for m in sources})
    return {
        "player": player_name,
        "tournament_filter": tournament,
        "years_filter": sorted(set(years or [])),
        "match_count": len(selected),
        "overall_summary": overall,
        "year_summaries": summaries,
        "matches": match_rows,
        "candidate_facts": candidate_facts,
        "archive_provenance": {
            "repositories": sorted({m.archive_repository for m in sources}),
            "commits": sorted({m.archive_commit_sha for m in sources}),
            "files": sorted({m.archive_file for m in sources}),
            "providers": dict(sorted({
                provider: sum(1 for m in sources if m.source_provider == provider)
                for provider in {m.source_provider for m in sources}
            }.items())),
        },
        "rights": {
            "status": "approved" if all_commercial else "blocked_or_unreviewed",
            "provider_rights_statuses": rights_statuses,
            "commercial_publication_allowed": all_commercial,
            "note": "Archive-derived facts are internal research only unless every contributing provider explicitly permits commercial publication and derived statistics.",
        },
        "review": {
            "human_fact_check_required": True,
            "human_rights_review_required": not all_commercial,
            "script_generation_allowed": False,
            "publishing_allowed": False,
        },
    }
