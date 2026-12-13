# BetterCourtSide

**See Tennis Differently.** A faceless, English-language tennis media brand for Instagram Reels and YouTube Shorts.

## Scope
- Instagram Reels
- YouTube Shorts
- YouTube long-form is explicitly out of scope for the initial release.

## Editorial pillars
1. The Numbers — verified stats, records, rankings and player comparisons.
2. The Stories — comebacks, milestones and surprising context.
3. The Rivalries — H2H comparisons and stylistic matchups.
4. The Court — timely results, tournament moments and news.
5. The Inside Game — tactics, technique and explainers.

## Workflow
Discover topic/assets → build evidence pack → fact-check → score editorial idea → write short-form script → verify media rights → render vertical master → adapt metadata per platform → quality gate → approve/publish → ingest metrics → learn.

## Principles
- No unlicensed broadcast clips or downloaded social videos.
- Public availability is not permission to reuse.
- Every third-party asset requires documented rights and platform permissions.
- No fabricated stats, quotes, match facts or attribution.
- Human approval stays enabled until quality is proven.
- No fake engagement, mass following or unsolicited DM automation.

## Development
Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

OpenAPI: http://127.0.0.1:8000/docs

Copy .env.example to .env. Never commit credentials.

## MVP
- [x] Repo bootstrap, scope and brand documentation
- [x] PostgreSQL schema for editorial, assets, rights, platform variants and metrics
- [x] FastAPI health and draft endpoints
- [ ] Tennis data adapters
- [ ] Research and fact-check orchestration
- [ ] Rights-aware video discovery
- [ ] Deterministic 9:16 renderer
- [ ] Instagram Reels publishing
- [ ] YouTube Shorts publishing
- [ ] Metrics ingestion and dashboard
