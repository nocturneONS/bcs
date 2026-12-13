# Tennis editorial research pipeline

## Primary research sources

The evergreen research runner now discovers tennis articles from the six requested publishers:

- BBC Sport — tennis RSS feed;
- ESPN Tennis — tennis RSS feed;
- The Guardian — tennis RSS feed;
- US Open — official news index;
- Wimbledon — official news index;
- Roland-Garros — official news index.

The runner does not use Wikipedia as its discovery source. RSS feeds are used for BBC, ESPN and The Guardian. For the three Grand Slam organizers, it reads the official news index, follows only article links on the publisher's own HTTPS host, and extracts a short description when available.

Each source is isolated: a timeout, malformed feed or HTTP error at one publisher is recorded and does not stop the other five. Network timeouts are bounded; the runner prints progress while checking publishers and while Gemini processes each article. Gemini requests run with a small concurrency limit rather than one-by-one.

## What the pipeline does

1. Reads article leads from the six approved publisher sources.
2. Keeps a short article excerpt and source URL for internal research context.
3. Sends each usable excerpt to the configured Gemini model.
4. Produces a research summary, candidate claims and missing-information questions.
5. Scores and deduplicates proposals against the editorial history.
6. Saves a report and optionally syncs only the shortlist to the Editorial Desk.

These are mostly editorial/news leads rather than an exhaustive historical database. For evergreen explainers about scoring, rules, rivalries, records and tennis history, use publisher material as corroboration and topic inspiration; do not assume a recent article alone establishes a historical claim.

## Run locally

With the BCS API running in one terminal and the existing .env loaded in another:

    cd ~/bcs
    source .venv/bin/activate
    set -a
    source .env
    set +a

    python scripts/research_evergreen_tennis.py \
      --limit 12 \
      --selection-limit 5 \
      --api-history

    python scripts/sync_editorial_shortlist.py \
      --report .cache/evergreen-tennis-research.json

The first command creates .cache/evergreen-tennis-research.json. The second persists only the shortlist through the protected local BCS API. Refresh /admin/editorial to see the proposals.

Options:

- --limit 1..30 controls how many article leads are researched.
- --selection-limit 1..20 controls the maximum number proposed for the review queue.
- --api-history excludes topics already selected or published in the BCS editorial history.
- --output PATH changes the report destination.

The workflow requires AI_ENABLED=true and GEMINI_API_KEY. It uses the existing allowlisted Gemini provider; no paid-model fallback is configured.

## Evidence, copyright and rights

- Publisher feeds and news indexes are discovery sources, not blanket content licenses.
- The report retains the original publisher, title and article URL for attribution and later review.
- Article excerpts are bounded and intended only as internal research context. Do not republish article text or close paraphrases without checking the publisher's terms and obtaining any required permission.
- No permission to reuse photographs, match footage, video, logos or other media is implied.
- Independently corroborate factual claims with suitable primary sources or reputable independent reporting before script approval.
- The Editorial Desk leaves rights status unassessed, fact-check status pending and approval status not approved. Research never clears rights or approves a topic automatically.

## Statistics from the PREDYKTOR archive

BCS has a read-only connector for annual PREDYKTOR CSVs and can aggregate player form, surface splits, season records and match statistics. However, the source registry blocks commercial publication and derived-statistics use for ATP, TDI, TNS, WTA API exports and legacy rows because provenance and licensing are not yet established.

Therefore, the evergreen runner does not ingest numerical claims from those archives. Statistical short ideas can be planned, but any archive-derived number remains blocked until its provider and commercial derived-data rights are cleared.

## Safety and publishing

All research packs remain proposals. No script is generated from Gemini claims alone, no media is downloaded, no draft is queued, and no content is published. Global and platform publishing switches remain disabled.
