import csv
import hashlib
import io
import json
import re
from datetime import UTC, date, datetime
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from archive_connector.models import ArchiveFileSummary, ArchiveSyncManifest


DEFAULT_REPOSITORY = "nocturneONS/predyktor"
DEFAULT_REF = "main"
MAX_FILE_BYTES = 20 * 1024 * 1024
REQUEST_TIMEOUT_SECONDS = 35
NORMALIZED_REQUIRED = {
    "match_date", "tour", "player_a", "player_b", "winner", "score", "source_provider"
}
LEGACY_REQUIRED = {"tourney_date", "tourney_name", "winner_name", "loser_name", "score"}
ARCHIVE_DIRECTORIES = (
    "data/archives",
    "archiwum/ATP",
    "archiwum/WTA",
    "archiwum/Challanger",
    "archiwum/Qualify",
)
NORMALIZED_FILE_RE = re.compile(r"^(atp|wta)-[0-9]{4}[.]csv$", re.IGNORECASE)
LEGACY_FILE_RE = re.compile(r"^[0-9]{4}[.]csv$")


def _http_get(url: str, *, accept: str = "application/json") -> bytes:
    request = Request(
        url,
        headers={
            "Accept": accept,
            "User-Agent": "BetterCourtSide-Predyktor-Archive-Connector/1.0",
        },
    )
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            if getattr(response, "status", 200) != 200:
                raise RuntimeError(f"Unexpected HTTP status {response.status} for {url}")
            payload = response.read(MAX_FILE_BYTES + 1)
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"Archive request failed for {url}: {exc}") from exc
    if len(payload) > MAX_FILE_BYTES:
        raise RuntimeError(f"Archive resource exceeds {MAX_FILE_BYTES} bytes: {url}")
    return payload


def _get_json(url: str):
    try:
        return json.loads(_http_get(url).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"GitHub returned invalid JSON for {url}") from exc


def _validate_repository(repository: str) -> tuple[str, str]:
    parts = repository.split("/")
    if len(parts) != 2 or not all(re.fullmatch(r"[A-Za-z0-9_.-]+", part) for part in parts):
        raise ValueError("Repository must use the owner/name format.")
    return parts[0], parts[1]


def _allowed_archive_path(path: str) -> bool:
    pure = PurePosixPath(path)
    if pure.is_absolute() or ".." in pure.parts:
        return False
    if len(pure.parts) == 3 and pure.parts[:2] == ("data", "archives"):
        return bool(NORMALIZED_FILE_RE.fullmatch(pure.name))
    if len(pure.parts) == 3 and pure.parts[0] == "archiwum":
        return pure.parts[1] in {"ATP", "WTA", "Challanger", "Qualify"} and bool(
            LEGACY_FILE_RE.fullmatch(pure.name)
        )
    return False


def _parse_csv_summary(path: str, payload: bytes) -> ArchiveFileSummary:
    try:
        text = payload.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
        columns = reader.fieldnames or []
        if not columns or len(columns) != len(set(columns)):
            raise ValueError("CSV has no header or contains duplicate column names.")
        normalized = path.startswith("data/archives/")
        required = NORMALIZED_REQUIRED if normalized else LEGACY_REQUIRED
        missing = sorted(required - set(columns))
        if missing:
            raise ValueError(f"CSV is missing required columns: {', '.join(missing)}")

        provider_counts: dict[str, int] = {}
        tour_counts: dict[str, int] = {}
        stat_columns = [
            column for column in columns
            if column.startswith(("w_", "l_", "stat_"))
        ]
        stat_nonempty = {column: 0 for column in stat_columns}
        seen_matches: set[tuple[str, ...]] = set()
        duplicate_rows = 0
        row_count = 0
        missing_provider = 0
        missing_match_id = 0
        invalid_date = 0
        missing_players = 0
        dates: list[date] = []
        for row in reader:
            if None in row:
                raise ValueError(f"Malformed CSV row at line {reader.line_num}.")
            row_count += 1
            for column in stat_columns:
                if str(row.get(column) or "").strip():
                    stat_nonempty[column] += 1
            if normalized:
                provider = str(row.get("source_provider") or "").strip().upper()
                tour = str(row.get("tour") or "Unknown").strip() or "Unknown"
                raw_date = str(row.get("match_date") or "").strip()
                match_id = str(row.get("source_match_id") or "").strip()
                player_a = str(row.get("player_a") or "").strip()
                player_b = str(row.get("player_b") or "").strip()
                winner = str(row.get("winner") or "").strip()
                tournament = str(row.get("tournament") or "").strip()
                score = str(row.get("score") or "").strip()
            else:
                provider = "LEGACY_UNATTRIBUTED"
                folder = PurePosixPath(path).parts[1]
                tour = "Challenger" if folder == "Challanger" else (
                    "Qualifying" if folder == "Qualify" else folder
                )
                raw_date = str(row.get("tourney_date") or "").strip()
                match_id = ":".join(
                    part for part in (str(row.get("tourney_id") or "").strip(),
                                      str(row.get("match_num") or "").strip()) if part
                )
                player_a = str(row.get("winner_name") or "").strip()
                player_b = str(row.get("loser_name") or "").strip()
                winner = player_a
                tournament = str(row.get("tourney_name") or "").strip()
                score = str(row.get("score") or "").strip()

            if not provider:
                missing_provider += 1
            provider_key = provider or "(missing)"
            provider_counts[provider_key] = provider_counts.get(provider_key, 0) + 1
            tour_counts[tour] = tour_counts.get(tour, 0) + 1
            if not match_id:
                missing_match_id += 1
            if not player_a or not player_b or not winner:
                missing_players += 1

            try:
                parsed_date = (
                    datetime.strptime(raw_date, "%Y%m%d").date()
                    if not normalized and len(raw_date) == 8
                    else date.fromisoformat(raw_date[:10])
                )
                dates.append(parsed_date)
            except ValueError:
                invalid_date += 1

            identity = (raw_date, tour.casefold(), tournament.casefold(),
                        player_a.casefold(), player_b.casefold(), score.casefold())
            if identity in seen_matches:
                duplicate_rows += 1
            seen_matches.add(identity)

    except (UnicodeDecodeError, csv.Error) as exc:
        raise ValueError(f"Invalid CSV archive {path}: {exc}") from exc

    return ArchiveFileSummary(
        path=path,
        cache_path=path,
        sha256=hashlib.sha256(payload).hexdigest(),
        size_bytes=len(payload),
        row_count=row_count,
        provider_counts=provider_counts,
        tour_counts=tour_counts,
        missing_provider_rows=missing_provider,
        missing_match_id_rows=missing_match_id,
        invalid_date_rows=invalid_date,
        missing_player_rows=missing_players,
        duplicate_match_rows=duplicate_rows,
        date_min=min(dates) if dates else None,
        date_max=max(dates) if dates else None,
        stat_coverage_pct={
            column: round(count / row_count * 100, 1) if row_count else 0.0
            for column, count in stat_nonempty.items()
        },
        columns=columns,
    )


def _list_archive_files(repository: str, commit_sha: str) -> list[dict]:
    owner, name = _validate_repository(repository)
    items: list[dict] = []
    for directory in ARCHIVE_DIRECTORIES:
        url = (
            f"https://api.github.com/repos/{owner}/{name}/contents/"
            f"{quote(directory, safe='/')}?ref={commit_sha}"
        )
        result = _get_json(url)
        if not isinstance(result, list):
            raise RuntimeError(f"Unexpected GitHub directory response for {directory}.")
        items.extend(
            item for item in result
            if isinstance(item, dict)
            and item.get("type") == "file"
            and _allowed_archive_path(str(item.get("path") or ""))
        )
    return sorted(items, key=lambda item: str(item.get("path") or ""))


def sync_predyktor_archives(
    cache_dir: str | Path,
    *,
    repository: str = DEFAULT_REPOSITORY,
    ref: str = DEFAULT_REF,
) -> ArchiveSyncManifest:
    """Download all supported annual CSVs from a pinned, public Git commit.

    This includes ATP, WTA, Challenger and Qualifying legacy seasons. Nothing is
    written to PREDYKTOR, NeonDB or the BCS Git repository.
    """
    owner, name = _validate_repository(repository)
    if not ref.strip() or len(ref) > 120:
        raise ValueError("A valid Git ref is required.")
    commit_url = f"https://api.github.com/repos/{owner}/{name}/commits/{quote(ref, safe='')}"
    commit = _get_json(commit_url)
    commit_sha = str((commit.get("sha") if isinstance(commit, dict) else "") or "")
    if not re.fullmatch(r"[0-9a-f]{40}", commit_sha):
        raise RuntimeError("GitHub did not return a valid commit SHA.")

    remote_files = _list_archive_files(repository, commit_sha)
    if not remote_files:
        raise RuntimeError("No supported annual ATP/WTA archive CSVs were found.")

    root = Path(cache_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    summaries: list[ArchiveFileSummary] = []
    for item in remote_files:
        path = str(item.get("path") or "")
        if not _allowed_archive_path(path):
            continue
        payload = _http_get(
            f"https://raw.githubusercontent.com/{owner}/{name}/{commit_sha}/{quote(path, safe='/')}",
            accept="text/csv, text/plain;q=0.9, */*;q=0.8",
        )
        summary = _parse_csv_summary(path, payload)
        target = root.joinpath(*PurePosixPath(path).parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + ".tmp")
        temporary.write_bytes(payload)
        temporary.replace(target)
        summaries.append(summary)

    manifest = ArchiveSyncManifest(
        manifest_version=2,
        repository=repository,
        requested_ref=ref,
        commit_sha=commit_sha,
        synced_at=datetime.now(UTC).isoformat(),
        files=summaries,
    )
    manifest_path = root / "manifest.json"
    temporary_manifest = root / "manifest.json.tmp"
    temporary_manifest.write_text(
        json.dumps(manifest.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary_manifest.replace(manifest_path)
    return manifest


def load_sync_manifest(cache_dir: str | Path) -> ArchiveSyncManifest | None:
    manifest_path = Path(cache_dir).expanduser() / "manifest.json"
    if not manifest_path.is_file():
        return None
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        return ArchiveSyncManifest.model_validate(data)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise RuntimeError(f"Cannot read archive sync manifest: {exc}") from exc
