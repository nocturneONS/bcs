# PREDYKTOR archive connector

BCS reads PREDYKTOR's existing annual CSV archives through a read-only GitHub connector. It does not connect to PREDYKTOR's Neon database, does not copy bookmaker odds or MTO flags into the BCS match model, and does not write to the source repository.

## Included archive families

- Normalized annual exports: data/archives/atp-YYYY.csv and data/archives/wta-YYYY.csv.
- Legacy annual archives: archiwum/ATP/YYYY.csv, archiwum/WTA/YYYY.csv, archiwum/Challanger/YYYY.csv and archiwum/Qualify/YYYY.csv.

Only those exact folders and annual filename patterns are synchronized. The connector resolves the requested ref to a commit SHA first, downloads files from that immutable SHA, records SHA-256 per file and writes a local manifest. This makes each research run reproducible even while the PREDYKTOR main branch continues to update.

## Local use

Install the application and run:

    python scripts/sync_predyktor_archives.py
    python scripts/audit_predyktor_archives.py

Optional overrides:

    python scripts/sync_predyktor_archives.py --ref main --cache-dir .cache/predyktor-archives

The default cache is .cache/predyktor-archives. It is local runtime data, is not committed to this repository and is not imported into PostgreSQL. Re-run the sync command to get the latest PREDYKTOR commit.

## GitHub Actions

Open Actions → PREDYKTOR archive sync and rights audit → Run workflow. Supply a branch, tag or commit SHA from PREDYKTOR (default: main). The workflow downloads the archives, performs the provenance/rights audit and uploads JSON reports plus the manifest as a 14-day artifact. It is manual-only; no background schedule is configured.

## Reader contract

The reader normalizes both schemas into a common match record with date, tour, tournament, players, winner, score, duration, available numeric match statistics and an exact provenance pointer (repository, commit, file and CSV row number). Legacy stats retain winner/loser orientation; newer stat_* columns retain their source participant labels. Odds and MTO fields are intentionally excluded.

The reader supports internal technical research by default. Passing commercial_only=True returns only rows for which both commercial publication and derived-statistics use have been explicitly approved in config/source_registry.json. The current registry approves no provider, so commercial_only=True currently returns zero rows by design.

## Operational boundaries

- The connector is read-only and fetches only public GitHub repository content.
- It does not use a GitHub token or any PREDYKTOR/Neon secret.
- It does not run on API requests; synchronization is an explicit CLI or manual workflow operation for now.
- It does not publish, persist, train models or update PREDYKTOR.
- CSV hashes and the exact source commit are retained for auditability.
- The cache is not a legal authorization. Rights must be reviewed separately before any data-derived claim is used in commercial public content.
