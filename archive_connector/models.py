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
    stat_coverage_pct: dict[str, float] = Field(default_factory=dict)
    columns: list[str] = Field(default_factory=list)


class ArchiveSyncManifest(BaseModel):
    manifest_version: int = 2
    repository: str
    requested_ref: str
    commit_sha: str
    synced_at: str
    files: list[ArchiveFileSummary]


class PlayerMatchSnapshot(BaseModel):
    archive_player_id: str | None = None
    name: str
    country_code: str | None = None
    handedness: str | None = None
    height_cm: float | None = None
    age_at_match: float | None = None
    ranking: int | None = None
    ranking_points: float | None = None
    seed: str | None = None
    entry: str | None = None
    stats: dict[str, float] = Field(default_factory=dict)


class NormalizedMatch(BaseModel):
    match_date: date
    tour: str
    tournament: str = ""
    city: str = ""
    country: str = ""
    surface: str = ""
    player_a: str
    player_b: str
    player_a_data: PlayerMatchSnapshot | None = None
    player_b_data: PlayerMatchSnapshot | None = None
    winner: str
    score: str
    sets_a: int | None = None
    sets_b: int | None = None
    result_type: str = "regular"
    duration_minutes: float | None = None
    match_metadata: dict[str, str | int | float | None] = Field(default_factory=dict)
    player_a_stats: dict[str, float] = Field(default_factory=dict)
    player_b_stats: dict[str, float] = Field(default_factory=dict)
    stats: dict[str, float] = Field(default_factory=dict)
    source_provider: str
    source_rights_status: str
    commercial_publication_allowed: bool = False
    source_match_id: str = ""
    archive_repository: str
    archive_commit_sha: str
    archive_file: str
    archive_row_number: int


class PlayerArchiveProfile(BaseModel):
    identity_key: str
    tour_group: str
    name: str
    archive_player_id: str | None = None
    country_code: str | None = None
    handedness: str | None = None
    height_cm: float | None = None
    latest_age: float | None = None
    latest_ranking: int | None = None
    latest_ranking_points: float | None = None
    first_match_date: date
    last_match_date: date
    match_count: int
    wins: int
    losses: int
    win_percentage: float
    form_last_10: list[str] = Field(default_factory=list)
    surface_records: dict[str, dict[str, int | float]] = Field(default_factory=dict)
    season_records: dict[str, dict[str, int | float]] = Field(default_factory=dict)
    surface_metrics: dict[str, dict[str, float]] = Field(default_factory=dict)
    season_metrics: dict[str, dict[str, float]] = Field(default_factory=dict)
    competitions: dict[str, int] = Field(default_factory=dict)
    metrics: dict[str, float] = Field(default_factory=dict)
    source_providers: dict[str, int] = Field(default_factory=dict)
    commercial_publication_allowed: bool = False
