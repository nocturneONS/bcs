from datetime import date

from pydantic import BaseModel, Field


class ArchiveFileSummary(BaseModel):
    path: str
    cache_path: str
    sha256: str
    size_bytes: int
    row_count: int
    provider_counts: dict[str, int] = Field(default_factory=dict)
    tour_counts: dict[str, int] = Field(default_factory=dict)
    missing_provider_rows: int = 0
    missing_match_id_rows: int = 0
    invalid_date_rows: int = 0
    missing_player_rows: int = 0
    duplicate_match_rows: int = 0
    date_min: date | None = None
    date_max: date | None = None
    columns: list[str] = Field(default_factory=list)


class ArchiveSyncManifest(BaseModel):
    manifest_version: int = 1
    repository: str
    requested_ref: str
    commit_sha: str
    synced_at: str
    files: list[ArchiveFileSummary]


class NormalizedMatch(BaseModel):
    match_date: date
    tour: str
    tournament: str = ""
    city: str = ""
    country: str = ""
    surface: str = ""
    player_a: str
    player_b: str
    winner: str
    score: str
    sets_a: int | None = None
    sets_b: int | None = None
    result_type: str = "regular"
    duration_minutes: float | None = None
    stats: dict[str, float] = Field(default_factory=dict)
    source_provider: str
    source_rights_status: str
    commercial_publication_allowed: bool = False
    source_match_id: str = ""
    archive_repository: str
    archive_commit_sha: str
    archive_file: str
    archive_row_number: int

