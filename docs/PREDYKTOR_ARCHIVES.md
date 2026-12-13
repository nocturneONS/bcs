# PREDYKTOR archive connector

BCS reads PREDYKTOR's annual CSV archives through a read-only GitHub connector. It does not connect to PREDYKTOR NeonDB, does not copy bookmaker odds or MTO flags into the BCS match model, and does not write to the source repository.

## Included archive seasons

The connector discovers every supported annual CSV file in the exact archive folders:

- Legacy ATP: archiwum/ATP/YYYY.csv.
- Legacy WTA: archiwum/WTA/YYYY.csv.
- Legacy Challenger: archiwum/Challanger/YYYY.csv.
- Legacy Qualifying: archiwum/Qualify/YYYY.csv.
- New normalized annual exports: data/archives/atp-YYYY.csv and data/archives/wta-YYYY.csv.

The current legacy repository contains 2020–2026 ATP, WTA and Challenger seasons. The 2020–2025 folders contain 60,621 match rows: 16,134 ATP, 14,557 WTA and 29,930 Challenger. Qualifying is included whenever an annual file exists. This connector does not hard-code the 2020–2025 window; future annual files that follow the naming convention are automatically discovered.

## Synchronization and reproducibility

The connector resolves the requested ref to an immutable commit SHA before downloading. Every cached file gets a SHA-256 checksum and a manifest entry with row counts, date range, tour distribution, provider counts, duplicate checks and per-stat-column coverage. This makes each research run reproducible while the PREDYKTOR main branch continues to update.

Only the exact approved archive folders and annual filename patterns are synchronized. Files are cached under .cache/predyktor-archives by default. This is local runtime data, is not committed to BCS, and is not imported into PostgreSQL.

## Local use

    python scripts/sync_predyktor_archives.py
    python scripts/audit_predyktor_archives.py
    python scripts/build_player_archive_profiles.py
    python scripts/research_player_archive.py --player "Matteo Berrettini" --tournament "Roland Garros" --years 2021,2026

The third command builds one multi-season profile per player using archive IDs when available. It outputs W/L record, last-10 form, surface and season records, plus separate surface_metrics and season_metrics. Available indicators include first/second serve percentages, service points won, service/return games won, break-point saving, aces, double faults, winners, unforced errors and average match duration. Richer WTA exports may also supply rally length, net-play, shot-type and return-winner metrics. Missing metrics remain absent rather than being imputed.

## Player-focused editorial research

`research_player_archive.py` creates a bounded dossier for one exact player name, optionally filtered by tournament and seasons. It compares annual W/L records, aces, serve percentages and available match durations, and includes match rows with archive file, CSV row, commit SHA, provider and rights status. Candidate facts are explicitly marked `archive_derived_unverified`; the report requires human fact-checking and blocks script generation and publishing. Walkovers are excluded from performance totals. This is a research aid, not an automatic script input or rights clearance. The report is written locally under the archive cache unless `--output` is supplied.

## GitHub Actions

Open Actions → PREDYKTOR archive sync and rights audit → Run workflow. Supply a branch, tag or commit SHA from PREDYKTOR (default: main). The workflow downloads archives, runs provenance/rights and coverage audits, builds multi-season player profiles, and uploads JSON reports, the manifest and player_profiles.json as a 14-day artifact. It is manual-only; no background schedule is configured.

## Reader contract

Both old winner/loser CSVs and newer participant A/B exports are normalized into a common match model. Each participant carries archive ID (when available), country code, handedness, height, age, ranking, ranking points, seed, entry and their own statistics. Match metadata includes tournament ID, match number, draw size, tournament level, indoor flag, best-of and round. Old winner/loser columns are mapped to per-player metrics; calculated indicators include first-serve-in %, first-serve-points-won %, second-serve-points-won %, total service-points-won %, break-points-saved %, service-games-won % and return-games-won %. The richer WTA export also preserves available point-pattern, rally, net-play, shot-type and return-winner statistics.

The reader excludes betting odds and MTO columns. Exact archive file, row number, source commit and source-provider status are retained for auditability.

The player profile builder merges ATP and Challenger appearances when their player IDs match. It deduplicates obvious duplicate match rows across overlapping archive families. For missing IDs, exact normalized names are used; fuzzy identity matching is not used.

## Rights boundary

The reader supports internal technical research by default. Passing commercial_only=True returns only rows for which both commercial publication and derived-statistics use have been explicitly approved in config/source_registry.json. The current registry approves no provider, so commercial_only=True currently returns zero rows by design.

The cache and ability to calculate a statistic are not legal authorizations. Unattributed legacy rows and all unreviewed sources remain blocked from commercial public use until their provenance and license terms are documented.
