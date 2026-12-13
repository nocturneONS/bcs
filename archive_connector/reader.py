import csv
from datetime import date, datetime
from pathlib import Path, PurePosixPath

from archive_connector.client import load_sync_manifest
from archive_connector.models import NormalizedMatch, PlayerMatchSnapshot
from archive_connector.registry import (
    commercial_provider_approved,
    load_source_registry,
    provider_policy,
)


LEGACY_STAT_FIELDS = {
    "ace": "aces",
    "df": "double_faults",
    "svpt": "service_points_played",
    "1stIn": "first_serves_in",
    "1stWon": "first_serve_points_won",
    "2ndWon": "second_serve_points_won",
    "SvGms": "service_games_played",
    "bpSaved": "break_points_saved",
    "bpFaced": "break_points_faced",
}
NORMALIZED_STAT_ALIASES = {
    "aces": ("aces", "shot_stats_aces", "acesss"),
    "double_faults": ("double_faults", "dblflt", "advanced_serve_stats_double_faults"),
    "service_points_played": ("service_points_played", "totservplayed"),
    "first_serves_in": (
        "first_serves_in",
        "ptsplayed1stserv",
        "advanced_serve_stats_first_serve_played",
    ),
    "first_serve_points_won": (
        "first_serve_points_won",
        "ptswon1stserv",
        "advanced_serve_stats_first_serve_won",
    ),
    "second_serve_points_won": (
        "second_serve_points_won",
        "advanced_serve_stats_second_serve_won",
    ),
    "service_points_won": ("total_service_points_won", "ptstotwonserv"),
    "service_games_played": ("service_games_played", "servgamesplayed"),
    "service_games_won": ("service_games_won",),
    "return_games_played": ("return_games_played", "returngamesplayed"),
    "return_games_won": ("return_games_won", "returngameswon"),
    "break_points_saved": (
        "break_points_saved",
        "advanced_break_point_stats_break_points_saved",
    ),
    "break_points_faced": (
        "break_points_faced",
        "advanced_break_point_stats_break_points_faced",
    ),
    "break_points_created": ("break_points_created",),
    "break_points_won": ("break_points_won",),
    "winners": ("total_winners", "advanced_shot_stats_winners_total"),
    "unforced_errors": ("total_unforced_errors", "advanced_shot_stats_unforced_errors_total"),
    "total_points_won": ("total_points_won", "totptswon"),
    "return_points_won": ("total_return_points_won",),,
    "break_points_won": (
        "break_points_won",
        "breakptsconv",
        "advanced_break_point_stats_break_points_converted",
    ),
    "return_winners": ("advanced_return_stats_return_winners",),
    "average_rally_length": ("advanced_rally_stats_average_rally_length",),
    "longest_rally": ("advanced_rally_stats_longest_rally",),
    "net_approaches": ("advanced_net_play_stats_net_approaches",),
    "successful_net_approaches": ("advanced_net_play_stats_net_approaches_successful",),
    "net_success_rate_pct": ("advanced_net_play_stats_net_success_rate",),
    "rally_0_4_shots_win_pct": (
        "advanced_rally_stats_points_won0_to4_shots_win_percentage",
    ),
    "rally_5_8_shots_win_pct": (
        "advanced_rally_stats_points_won5_to8_shots_win_percentage",
    ),
    "rally_9_plus_shots_win_pct": (
        "advanced_rally_stats_points_won9_plus_shots_win_percentage",
    ),
    "rallies_20_plus_win_pct": ("advanced_rally_stats_rallies20_plus_win_percentage",),
    "winners_backhand": ("advanced_shot_stats_winners_backhand",),
    "winners_forehand": ("advanced_shot_stats_winners_forehand",),
    "winners_volley": ("advanced_shot_stats_winners_volley",),
    "unforced_errors_backhand": ("advanced_shot_stats_unforced_errors_backhand",),
    "unforced_errors_forehand": ("advanced_shot_stats_unforced_errors_forehand",),
    "smashes": ("advanced_shot_stats_smashes",),
    "drop_shots": ("advanced_shot_stats_drop_shots",),
    "service_winners": ("advanced_serve_stats_service_winners",),
}


def _number(value: object) -> float | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _optional_int(value: object) -> int | None:
    number = _number(value)
    return int(number) if number is not None and number.is_integer() else None


def _optional_text(value: object) -> str | None:
    raw = str(value or "").strip()
    return raw or None


def _parse_date(value: object, *, legacy: bool) -> date | None:
    raw = str(value or "").strip()
    try:
        return datetime.strptime(raw, "%Y%m%d").date() if legacy else date.fromisoformat(raw[:10])
    except ValueError:
        return None


def _provider_for(path: str, raw_provider: object) -> str:
    provider = str(raw_provider or "").strip().upper()
    if provider:
        return provider
    if path.startswith("archiwum/"):
        return "LEGACY_UNATTRIBUTED"
    if path.startswith("data/archives/wta-"):
        return "WTA_API_UNATTRIBUTED"
    return "UNKNOWN"


def _add_derived_stats(stats: dict[str, float]) -> dict[str, float]:
    result = dict(stats)

    # Some normalized feeds expose total service points won rather than a
    # dedicated second-serve total. Derive the missing component only when the
    # inputs are sufficient.
    if (
        "second_serve_points_won" not in result
        and "service_points_won" in result
        and "first_serve_points_won" in result
    ):
        result["second_serve_points_won"] = max(
            0.0, result["service_points_won"] - result["first_serve_points_won"]
        )
    if (
        "service_points_won" not in result
        and "first_serve_points_won" in result
        and "second_serve_points_won" in result
    ):
        result["service_points_won"] = (
            result["first_serve_points_won"] + result["second_serve_points_won"]
        )

    def ratio(key: str, numerator: str, denominator: str) -> None:
        top, bottom = result.get(numerator), result.get(denominator)
        if top is not None and bottom is not None and bottom > 0:
            result[key] = round(top / bottom * 100, 2)

    ratio("first_serve_in_pct", "first_serves_in", "service_points_played")
    ratio("first_serve_points_won_pct", "first_serve_points_won", "first_serves_in")
    if "service_points_played" in result and "first_serves_in" in result:
        second_serve_attempts = result["service_points_played"] - result["first_serves_in"]
        if second_serve_attempts > 0 and "second_serve_points_won" in result:
            result["second_serve_points_won_pct"] = round(
                result["second_serve_points_won"] / second_serve_attempts * 100, 2
            )
    ratio("service_points_won_pct", "service_points_won", "service_points_played")
    ratio("break_points_saved_pct", "break_points_saved", "break_points_faced")
    ratio("service_games_won_pct", "service_games_won", "service_games_played")
    ratio("return_games_won_pct", "return_games_won", "return_games_played")

    if "aces" in result and result.get("service_games_played", 0) > 0:
        result["aces_per_service_game"] = round(
            result["aces"] / result["service_games_played"], 3
        )
    if "double_faults" in result and result.get("service_games_played", 0) > 0:
        result["double_faults_per_service_game"] = round(
            result["double_faults"] / result["service_games_played"], 3
        )
    return result


def _legacy_stats(row: dict[str, str], side: str) -> dict[str, float]:
    stats: dict[str, float] = {}
    prefix = "w" if side == "winner" else "l"
    for raw_metric, canonical in LEGACY_STAT_FIELDS.items():
        value = _number(row.get(f"{prefix}_{raw_metric}"))
        if value is not None:
            stats[canonical] = value
    return _add_derived_stats(stats)


def _normalized_stats(row: dict[str, str], suffix: str) -> dict[str, float]:
    raw_stats: dict[str, float] = {}
    suffix_token = f"_{suffix}"
    for key, value in row.items():
        if key.startswith("stat_") and key.endswith(suffix_token):
            number = _number(value)
            if number is not None:
                raw_stats[key[5 : -len(suffix_token)]] = number
    for canonical, aliases in NORMALIZED_STAT_ALIASES.items():
        for alias in aliases:
            if alias in raw_stats:
                raw_stats[canonical] = raw_stats[alias]
                break
    return _add_derived_stats(raw_stats)


def _legacy_player(
    row: dict[str, str],
    side: str,
    stats: dict[str, float],
) -> PlayerMatchSnapshot:
    return PlayerMatchSnapshot(
        archive_player_id=_optional_text(row.get(f"{side}_id")),
        name=str(row.get(f"{side}_name") or "").strip(),
        country_code=_optional_text(row.get(f"{side}_ioc")),
        handedness=_optional_text(row.get(f"{side}_hand")),
        height_cm=_number(row.get(f"{side}_ht")),
        age_at_match=_number(row.get(f"{side}_age")),
        ranking=_optional_int(row.get(f"{side}_rank")),
        ranking_points=_number(row.get(f"{side}_rank_points")),
        seed=_optional_text(row.get(f"{side}_seed")),
        entry=_optional_text(row.get(f"{side}_entry")),
        stats=stats,
    )


def _normalized_player(
    row: dict[str, str],
    side: str,
    name: str,
    stats: dict[str, float],
) -> PlayerMatchSnapshot:
    return PlayerMatchSnapshot(
        name=name,
        stats=stats,
    )


def _normalise_row(
    row: dict[str, str],
    *,
    path: str,
    commit_sha: str,
    row_number: int,
    repository: str,
    registry: dict,
) -> NormalizedMatch | None:
    legacy = path.startswith("archiwum/")
    match_date = _parse_date(
        row.get("tourney_date") if legacy else row.get("match_date"),
        legacy=legacy,
    )
    if match_date is None:
        return None

    match_metadata: dict[str, str | int | float | None] = {}
    if legacy:
        player_a = str(row.get("winner_name") or "").strip()
        player_b = str(row.get("loser_name") or "").strip()
        winner = player_a
        folder = PurePosixPath(path).parts[1]
        tour = "Challenger" if folder == "Challanger" else (
            "Qualifying" if folder == "Qualify" else folder
        )
        tournament = str(row.get("tourney_name") or "").strip()
        source_match_id = ":".join(
            part for part in (
                str(row.get("tourney_id") or "").strip(),
                str(row.get("match_num") or "").strip(),
            ) if part
        )
        surface = str(row.get("surface") or "").strip()
        result_type = "regular"
        duration = _number(row.get("minutes"))
        sets_a = sets_b = None
        player_a_stats = _legacy_stats(row, "winner")
        player_b_stats = _legacy_stats(row, "loser")
        player_a_data = _legacy_player(row, "winner", player_a_stats)
        player_b_data = _legacy_player(row, "loser", player_b_stats)
        stats = {
            f"{metric}_winner": value for metric, value in player_a_stats.items()
        }
        stats.update({
            f"{metric}_loser": value for metric, value in player_b_stats.items()
        })
        match_metadata = {
            "tourney_id": _optional_text(row.get("tourney_id")),
            "match_num": _optional_int(row.get("match_num")),
            "draw_size": _optional_int(row.get("draw_size")),
            "tournament_level": _optional_text(row.get("tourney_level")),
            "indoor": _optional_text(row.get("indoor")),
            "best_of": _optional_int(row.get("best_of")),
            "round": _optional_text(row.get("round")),
        }
    else:
        player_a = str(row.get("player_a") or "").strip()
        player_b = str(row.get("player_b") or "").strip()
        winner = str(row.get("winner") or "").strip()
        tour = str(row.get("tour") or "Unknown").strip() or "Unknown"
        tournament = str(row.get("tournament") or "").strip()
        source_match_id = str(row.get("source_match_id") or "").strip()
        surface = str(row.get("surface") or "").strip()
        result_type = str(row.get("result_type") or "regular").strip() or "regular"
        duration = _number(row.get("duration"))
        sets_a = _optional_int(row.get("sets_a"))
        sets_b = _optional_int(row.get("sets_b"))
        player_a_stats = _normalized_stats(row, "a")
        player_b_stats = _normalized_stats(row, "b")
        player_a_data = _normalized_player(row, "a", player_a, player_a_stats)
        player_b_data = _normalized_player(row, "b", player_b, player_b_stats)
        stats = {}
        for key, value in row.items():
            if key.startswith("stat_"):
                number = _number(value)
                if number is not None:
                    stats[key] = number
        match_metadata = {
            "source_event_id": _optional_text(row.get("source_event_id")),
            "source_event_year": _optional_int(row.get("source_event_year")),
            "stats_basic_complete": _optional_int(row.get("stats_basic_complete")),
            "stats_advanced_complete": _optional_int(row.get("stats_advanced_complete")),
        }

    if not player_a or not player_b or not winner:
        return None

    source_provider = _provider_for(path, row.get("source_provider"))
    policy = provider_policy(source_provider, registry)
    return NormalizedMatch(
        match_date=match_date,
        tour=tour,
        tournament=tournament,
        city=str(row.get("city") or "").strip(),
        country=str(row.get("country") or "").strip(),
        surface=surface,
        player_a=player_a,
        player_b=player_b,
        player_a_data=player_a_data,
        player_b_data=player_b_data,
        winner=winner,
        score=str(row.get("score") or "").strip(),
        sets_a=sets_a,
        sets_b=sets_b,
        result_type=result_type,
        duration_minutes=duration,
        match_metadata=match_metadata,
        player_a_stats=player_a_stats,
        player_b_stats=player_b_stats,
        stats=stats,
        source_provider=source_provider,
        source_rights_status=str(policy.get("rights_status") or "unknown"),
        commercial_publication_allowed=commercial_provider_approved(source_provider, registry),
        source_match_id=source_match_id,
        archive_repository=repository,
        archive_commit_sha=commit_sha,
        archive_file=path,
        archive_row_number=row_number,
    )


def load_cached_matches(
    cache_dir: str | Path,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    commercial_only: bool = False,
    registry_path: str | Path | None = None,
) -> list[NormalizedMatch]:
    """Read match facts from cache; betting odds and MTO fields are never exposed."""
    root = Path(cache_dir).expanduser().resolve()
    manifest = load_sync_manifest(root)
    if manifest is None:
        raise FileNotFoundError(f"No PREDYKTOR archive manifest in {root}. Run archive sync first.")
    registry = load_source_registry(registry_path)
    matches: list[NormalizedMatch] = []

    for item in manifest.files:
        relative = PurePosixPath(item.path)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"Unsafe archive path in manifest: {item.path}")
        path = root.joinpath(*relative.parts)
        if not path.is_file():
            raise FileNotFoundError(f"Cached archive file is missing: {item.path}")
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, strict=True)
            for row_number, row in enumerate(reader, start=2):
                if None in row:
                    continue
                match = _normalise_row(
                    row,
                    path=item.path,
                    commit_sha=manifest.commit_sha,
                    row_number=row_number,
                    repository=manifest.repository,
                    registry=registry,
                )
                if match is None:
                    continue
                if start_date and match.match_date < start_date:
                    continue
                if end_date and match.match_date > end_date:
                    continue
                if commercial_only and not match.commercial_publication_allowed:
                    continue
                matches.append(match)
    return matches
