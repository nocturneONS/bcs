import csv
from datetime import date, datetime
from pathlib import Path, PurePosixPath

from archive_connector.client import load_sync_manifest
from archive_connector.models import NormalizedMatch
from archive_connector.registry import commercial_provider_approved, load_source_registry, provider_policy


LEGACY_STAT_MAP = {
    "w_ace": "aces_winner", "l_ace": "aces_loser",
    "w_df": "double_faults_winner", "l_df": "double_faults_loser",
    "w_svpt": "service_points_played_winner", "l_svpt": "service_points_played_loser",
    "w_1stIn": "first_serves_in_winner", "l_1stIn": "first_serves_in_loser",
    "w_1stWon": "first_serve_points_won_winner", "l_1stWon": "first_serve_points_won_loser",
    "w_2ndWon": "second_serve_points_won_winner", "l_2ndWon": "second_serve_points_won_loser",
    "w_SvGms": "service_games_played_winner", "l_SvGms": "service_games_played_loser",
    "w_bpSaved": "break_points_saved_winner", "l_bpSaved": "break_points_saved_loser",
    "w_bpFaced": "break_points_faced_winner", "l_bpFaced": "break_points_faced_loser",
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
    match_date = _parse_date(row.get("tourney_date") if legacy else row.get("match_date"), legacy=legacy)
    if match_date is None:
        return None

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
            part for part in (str(row.get("tourney_id") or "").strip(),
                              str(row.get("match_num") or "").strip()) if part
        )
        surface = str(row.get("surface") or "").strip()
        result_type = "regular"
        duration = _number(row.get("minutes"))
        sets_a = sets_b = None
        stats: dict[str, float] = {}
        for raw_key, target_key in LEGACY_STAT_MAP.items():
            number = _number(row.get(raw_key))
            if number is not None:
                stats[target_key] = number
        for key in ("winner_rank", "loser_rank", "winner_rank_points", "loser_rank_points"):
            number = _number(row.get(key))
            if number is not None:
                stats[key] = number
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
        stats = {}
        for key, value in row.items():
            if key.startswith("stat_"):
                number = _number(value)
                if number is not None:
                    stats[key] = number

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
        winner=winner,
        score=str(row.get("score") or "").strip(),
        sets_a=sets_a,
        sets_b=sets_b,
        result_type=result_type,
        duration_minutes=duration,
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
    """Read normalized match facts from cache; betting odds and MTO are never exposed."""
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
