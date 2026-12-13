# BetterCourtSide

**See Tennis Differently.** A faceless, English-language tennis media brand for Instagram Reels and YouTube Shorts.

## Scope

- Instagram Reels
- YouTube Shorts
- YouTube long-form is explicitly out of scope for the initial release.

## Editorial pillars

1. **The Numbers** — verified stats, records, rankings and player comparisons.
2. **The Stories** — comebacks, milestones and surprising context.
3. **The Rivalries** — head-to-head comparisons and stylistic matchups.
4. **The Court** — tournament moments, tennis history and rules.
5. **The Inside Game** — tactics, technique and explainers.

## Core workflow

Discover evergreen topic/assets → build evidence pack → fact-check → score the idea → write a short-form script → verify media rights → render a vertical master → adapt metadata per platform → quality gate → approve/publish → ingest metrics → learn.

One editorial idea can produce two separate platform variants. We do not blindly repost identical metadata or ignore each platform's publishing constraints.

The primary research lane is evergreen content, not live news. Topics can come from tennis statistics (once data rights are cleared), match and player history, rules, equipment, rivalries, Wikipedia research and reputable web sources. ATP/WTA live news discovery remains optional and must not block production. See docs/EVERGREEN_RESEARCH.md.

## Principles

- No unlicensed broadcast clips or downloaded social videos.
- Public availability is not permission to reuse.
- Every third-party asset requires documented rights and platform permissions.
- No fabricated stats, quotes, match facts or attribution.
- Human approval stays enabled until quality is proven.
- No fake engagement, mass following or unsolicited DM automation.
- Publishing is disabled by default; YouTube uploads default to private.

## Development

Python 3.11+ and FFmpeg/ffprobe for local video validation.

    python -m venv .venv
    source .venv/bin/activate
    pip install -e ".[dev]"
    cp .env.example .env
    uvicorn app.main:app --reload

OpenAPI: http://127.0.0.1:8000/docs

Never commit .env, OAuth client JSON or OAuth token JSON.

## Evergreen research

With the API running locally, create a shortlist from the curated tennis-history and tennis-culture topic bank:

    python scripts/research_evergreen_tennis.py --limit 12 --selection-limit 5 --api-history
    python scripts/sync_editorial_shortlist.py --report .cache/evergreen-tennis-research.json

The research runner uses Wikipedia article text as a starting point and Gemini to prepare source-linked research notes. All claims remain unverified and require independent corroboration. Article text is subject to CC BY-SA 4.0 attribution/share-alike requirements; embedded images and video are not covered by that text license. See docs/EVERGREEN_RESEARCH.md.

The PREDYKTOR archive connector can calculate historical player and match statistics, but the current provider registry blocks commercial derived-statistics use until source provenance and licenses are confirmed. No archive-derived numbers are added to publishable scripts before that gate is cleared.

## PREDYKTOR archive connector

BCS reads PREDYKTOR's annual CSV archives in read-only mode. It supports both normalized data/archives exports and legacy annual archiwum folders. It does not access PREDYKTOR NeonDB, bookmaker odds or MTO records. See docs/PREDYKTOR_ARCHIVES.md and docs/SOURCE_RIGHTS_AUDIT.md.

    python scripts/sync_predyktor_archives.py
    python scripts/audit_predyktor_archives.py
    python scripts/build_player_archive_profiles.py

The profile builder creates multi-season W/L records, recent form, surface and season splits, ranking snapshots and serve metrics. The manual GitHub Actions workflow runs all three commands and uploads sync, rights, coverage and player-profile JSON reports as a 14-day artifact. All current source-provider policies remain blocked for commercial publication until licensing and provenance are verified.

Local API status: GET /api/v1/archives/status. This route reads the local manifest only and does not trigger a network sync.

## Direct platform integrations

BetterCourtSide talks directly to the YouTube Data API and Meta's Instagram API with Instagram Login. No third-party publishing intermediary is needed. See docs/SOCIAL_INTEGRATIONS.md for OAuth permissions, channel inventory, the approved legacy-upload privacy workflow, the read-only playlist visibility audit and the tightly scoped legacy-playlist privacy workflow. See docs/REBRAND_KIT.md for the proposed BetterCourtSide channel identity and relaunch checklist. The manual YouTube legacy archive workflow starts in dry-run mode and requires an explicit apply input.

The YouTube upload inventory is read-only by default. Its optional apply mode changes only public/unlisted uploads to private; it does not delete videos or playlists. Instagram Reels publishing requires both publishing flags, human approval and cleared media rights.

## YouTube OAuth setup

See docs/YOUTUBE_SHORTS.md. Use the Google identity that owns/manages the channel to be rebranded. Verify the channel printed by the OAuth script before enabling uploads.

## MVP

- [x] Repo bootstrap, scope and brand documentation
- [x] PostgreSQL schema for editorial, assets, rights, platform variants and metrics
- [x] FastAPI health and draft endpoints
- [x] Rights gate and vertical/square Shorts format validation
- [x] YouTube OAuth, upload, existing-upload privacy audit and Shorts analytics adapters (publishing disabled by default)
- [x] Direct Instagram Login Graph API Reels adapter (account authorization and live test pending)
- [x] Read-only connector for PREDYKTOR annual CSV archives
- [x] Source provenance and commercial-rights registry (all unverified providers blocked)
- [x] Multi-season player profile and serve-stat aggregation from legacy archives
- [ ] Execute first full archive sync and inspect the resulting archive, audit and player-profile artifact
- [ ] Automated research and fact-check orchestration
- [ ] Build graphical editorial approval dashboard and connect it to the protected history API
- [x] Opt-in Gemini free-tier research-assist API (disabled by default; human review required)
- [x] Persistent editorial history, duplicate avoidance and protected decision-audit API (database migration must be applied to the configured BCS database)
- [x] News discovery adapter (optional ATP/WTA metadata and links only)
- [x] Evergreen tennis research discovery from Wikipedia and Gemini (human review and license checks required)
- [ ] Add further reputable historical and statistical sources with explicit reuse terms
- [ ] Clear source-provider rights for commercial derived-statistics use
- [ ] Rights-aware video discovery
- [ ] Deterministic 9:16 renderer
- [x] Re-authorize YouTube with video-management scope and archive legacy uploads (final API inventory confirmed zero eligible non-private legacy uploads)
- [x] Review YouTube playlist visibility with the read-only playlist audit (two legacy playlists identified)
- [ ] Set the two approved legacy playlists to private
- [ ] Configure Instagram Login and run a private/draft container readiness test
- [ ] Verify first private YouTube upload
- [ ] Metrics ingestion and dashboard
