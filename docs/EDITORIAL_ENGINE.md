# Editorial engine — first implementation

The editorial draft endpoint now produces a deterministic, source-traceable short-form script scaffold. It does **not** call an LLM, discover facts on the web, verify that a source is truthful, download footage, persist drafts to PostgreSQL, or publish content. Those are separate integrations and are intentionally not implied by this endpoint.

## Create a draft

POST /api/v1/editorial/drafts with a JSON body containing:

- topic and one of the five editorial pillars;
- one or more evidence sources (title, publisher, URL and source type);
- one or more factual statements, each referencing existing source IDs;
- target platforms and optional editorial scoring dimensions.

The API returns a draft with a hook, voiceover, beat sheet, on-screen text and separate platform variants. Evidence beats preserve fact IDs and source IDs so a reviewer can trace every factual line back to its supplied source.

## Editorial score

The optional 0–100 idea score weights relevance and visual potential most heavily. Novelty and emotion also contribute; production effort reduces the score. It is an editorial triage aid, not a prediction of reach.

## Mandatory gates

A draft starts as needs_human_review with pending_human_fact_check. The publish-gate function requires source linkage, a completed human fact-check, documented asset rights for each destination platform, explicit human approval, the global publishing switch and that platform's own publishing switch. It only returns a report; it never uploads or publishes.

Unknown, rejected, expired or platform-unapproved media is blocked. Every cleared asset must carry a proof_reference. Real match footage is not assumed to be reusable simply because it is publicly viewable.

## Current limitations

- Facts and sources must be supplied by an editor; automated discovery and source fetching are not wired in yet.
- The first generator is deterministic and deliberately conservative; it formats evidence rather than inventing analysis or statistics.
- Drafts are returned by the API but are not yet saved to the database.
- No media renderer, automatic captions, approval UI or publishing queue is connected to this module.


## Official tennis news discovery

A metadata-only ATP/WTA discovery adapter is available:

    python scripts/discover_tennis_news.py --limit-per-provider 30

It fetches the official ATP Tour and WTA news listing pages, extracts structured article metadata or listing headline links, and writes `.cache/tennis-news-leads.json`. Each lead contains publisher, headline, official URL, optional publication date and discovery timestamp. It does not fetch article bodies, copy photographs/video, or treat a headline as verified fact. Every lead is for topic discovery only; factual claims must still be independently checked against reliable sources and recorded in an evidence pack. Only HTTPS URLs on the respective official tour domains are accepted.

Run the manual GitHub Actions workflow `Discover official tennis news` to generate the same JSON report as a 14-day artifact. The discovery output is not yet persisted to PostgreSQL or connected to automatic script generation. It is an input to the next research/fact-check orchestration stage.

## AI-assisted research (free-tier, opt-in)

The first AI provider is Google Gemini, behind a small provider adapter:

- 'gemini-3.8-flash' is the default research model.
- 'gemini-3.1-flash-lite' is the lower-cost/throughput alternative.
- Only these two model IDs are accepted by the adapter. There is no automatic paid-model fallback and no OpenRouter/Meta fallback.
- The API remains disabled by default. Configure 'GEMINI_API_KEY' and explicitly set 'AI_ENABLED=true' only after creating a Gemini API project that remains on the Free usage tier.
- **Important:** a model ID does not itself guarantee free billing. Google applies quotas according to the project's usage tier. Do not link a billing account or enable paid usage for this project if the hard requirement is zero spend. Free-tier limits are dynamic and visible in Google AI Studio.
- Google says unpaid-tier content may generally be used to improve its products. Its additional terms say the Paid Services data-use terms apply to EEA/UK/Swiss users even on unpaid Gemini API quota; those terms say prompts and responses are not used to improve products. Do not send secrets, personal data, private account information or confidential material regardless.
- Google requires Paid Services when making API clients available to users in the EEA, Switzerland or UK. This BCS integration is for internal editorial use only and must not be exposed as a public/customer-facing AI feature while using unpaid quota. The research endpoint requires 'AI_RESEARCH_ADMIN_TOKEN'.

The internal endpoint 'POST /api/v1/editorial/research-assist' requires an administrator Bearer token and accepts a topic and up to eight editor-supplied source excerpts. It asks the model for a possible angle, a short synthesis, candidate claims linked to supplied source IDs, and missing information. It does not browse the web, retrieve article bodies, or treat a claim as verified. Unknown source IDs are rejected in code. All results remain 'needs_human_review' and 'pending_human_fact_check'; the endpoint cannot publish or queue content.

Check non-secret configuration with 'GET /api/v1/editorial/ai/status'. The AI feature is separate from the deterministic draft endpoint. Keep the provider key in the deployment secret store, never in Git or a chat message.


## Local Gemini smoke test

After setting `AI_ENABLED=true`, `GEMINI_API_KEY`, `AI_RESEARCH_ADMIN_TOKEN`, and a free-tier model in the local, git-ignored `.env`, run:

    python scripts/test_gemini_connection.py

The script sends one synthetic excerpt (no real tennis facts or private data), validates the provider response against the editorial schema, and prints only the model name and pass/fail summary. It never prints credentials. It does not publish, queue, or persist anything. A successful test confirms that this local environment can reach the configured Gemini model; it does not verify the account's future quota or guarantee availability beyond Google's current Free tier limits.


## Protected endpoint smoke test

After the local API settings are configured, run:

    python scripts/test_research_assist_endpoint.py

This uses FastAPI's in-process test client and sends one synthetic excerpt through the actual protected `POST /api/v1/editorial/research-assist` route. It verifies the admin-token gate, provider call, response schema and the mandatory human-review / no-queue statuses. It never prints credentials or source text and does not publish or persist content.

## Combined research-to-draft workflow

The protected endpoint `POST /api/v1/editorial/workflow/prepare` connects the research assistant to the deterministic short-form draft builder. It accepts:

- a topic and editorial pillar;
- up to eight editor-supplied source excerpts (with stable source IDs, publisher and URL);
- one or more editor-supplied facts, each linked to those source IDs;
- optional editorial angle, platform targets and idea scores.

The endpoint runs Gemini research assistance first and then builds the script scaffold. The editor's explicit angle takes precedence over the AI-suggested angle. Crucially, AI candidate claims and the AI summary are returned in the separate `research` object and are **never copied into the script's factual beats**. Only `editor_supplied_facts` become evidence beats. Source IDs are validated before the model call and again by the existing draft model.

The result includes both `research` and `draft`, the actual model used, and the current publishing switch. The draft remains `needs_human_review`, `pending_human_fact_check`, `not_approved` and `not_queued`. This endpoint does not save, render, queue or publish anything. It is an internal editor-assist step, not an autonomous newsroom.

Example request shape (replace all example material with editor-reviewed content):

```json
{
  "topic": "A tactical shift behind the match result",
  "pillar": "the_numbers",
  "sources": [
    {
      "id": "official-report",
      "title": "Official match report",
      "publisher": "ATP Tour",
      "url": "https://www.atptour.com/en/news/example",
      "excerpt": "Editor-provided excerpt of at least 20 characters.",
      "source_type": "official"
    }
  ],
  "editor_supplied_facts": [
    {
      "id": "fact-1",
      "statement": "A factual sentence checked by the editor against the cited source.",
      "source_ids": ["official-report"]
    }
  ],
  "target_platforms": ["instagram_reels", "youtube_shorts"]
}
```

Call it with the same administrator header used by research-assist:

```http
Authorization: Bearer <AI_RESEARCH_ADMIN_TOKEN>
```

The AI status route reports the configured model and non-secret configuration only; it does not imply that a request has been made or that quota is available.

## Automated ATP/WTA discovery to Gemini research packs

The manual GitHub Actions workflow **Research official tennis news with Gemini** connects the official news discovery adapter to bounded article-excerpt extraction and the existing Gemini research assistant:

1. Fetch the official ATP and WTA news listing pages and collect up to the requested number of metadata leads.
2. Keep only HTTPS article URLs on the respective official tour domains.
3. Fetch each selected article page with a 1 MB response-size cap, 20-second timeout and redirect-host validation.
4. Extract a short excerpt from the article description and paragraph text; no images, video, scripts or other media are downloaded.
5. Send each excerpt with its title, publisher and official URL to the allowlisted Gemini model.
6. Save a JSON report as a 14-day GitHub Actions artifact.

To enable the workflow, add the Gemini API key as the repository Actions secret `GEMINI_API_KEY`. The workflow sets `AI_ENABLED=true` only for that run and uses `gemini-3.8-flash`; it does not configure a billing account or paid fallback. Google Free-tier quotas and availability still apply.

For a local run, configure the same `AI_ENABLED=true` and `GEMINI_API_KEY` values in the ignored local `.env`, then run:

    python scripts/research_official_tennis_news.py --max-leads 10

The report includes the source lead, extracted excerpt, Gemini research suggestions, actual model and review statuses. Failed article fetches or model requests are recorded per lead so one failure does not discard other results.

**Important boundary:** this creates research packs, not verified facts or finished publishable scripts. Gemini candidate claims stay separate from the factual draft model. An editor must independently verify each claim and explicitly enter approved facts into the protected workflow before a script is generated. This runner does not save to the production database, render video, queue, approve or publish anything. The report is temporary and retained as a workflow artifact for 14 days.

## Editorial topic scoring, ranking and duplicate grouping

The automated ATP/WTA research runner now appends deterministic triage to each result and a best-first `ranked_topics` list:

- **Recency (0–25):** publication age, with an explicit low score when the date is unknown.
- **Tennis relevance (0–20):** tennis-domain signals in the headline, angle, summary and excerpt.
- **Novelty signals (0–15):** terms such as first, record, milestone, debut and streak.
- **Emotional hook (0–15):** signals such as comeback, upset, rivalry and dramatic.
- **Visual potential (0–15):** signals such as final, trophy, match, court and celebration.
- **Evidence readiness (0–25):** availability of a sufficiently long excerpt, candidate claims and missing-information penalties.

The total is capped at 100. Priority bands are high (75+), medium (55–74) and low (below 55). Research failures are capped at 35 and cannot become high priority. Scores are transparent editorial heuristics, not an ML prediction, audience-performance guarantee or factual assessment. The breakdown is included in JSON so an editor can see why a topic ranked as it did.

Duplicate grouping first compares canonical official URLs (ignoring query strings, fragments and a leading `www`), then uses conservative title-token similarity. A cluster retains its highest-ranked lead and lists the other matching ATP/WTA leads as related leads. The original full research records remain in `items`; `ranked_topics` is the deduplicated review queue. This is a review aid, not a claim that two articles are identical in every detail.

The report's `triage_summary` includes discovered count, unique story-cluster count, grouped duplicate count, priority counts and the five highest-ranked topics. No score overrides the mandatory independent fact-check, rights review or human approval. A high score only means "review this first".

## Editorial selection and shortlist

The official-news research runner now creates an `editorial_shortlist` after scoring and duplicate grouping. It proposes up to five topics by default; change this with `--selection-limit`. Each proposal includes:

- the lead headline, publisher and source URL;
- triage score and priority;
- a suggested editorial pillar from the existing five-pillar taxonomy;
- a question-style hook prompt and a conservative story direction;
- explicit editor-selection, fact-check, rights and approval statuses.

Pillar assignment is a deterministic keyword heuristic. Hook prompts are questions for the editor, not factual statements. The story direction describes what to verify and how to approach the story; it is not a script. Low-priority topics are held back. The shortlist never generates a script, marks a story fact-checked, clears media rights, approves a topic or queues publication.

### Previously used topics

The runner can exclude topics already covered if an editorial history JSON file is supplied:

    python scripts/research_official_tennis_news.py --max-leads 10 --selection-limit 5 --history editorial/used_topics.json

The history file must be a JSON array of objects. Each object may contain `title` and/or `url`, for example:

```json
[
  {
    "title": "Previously covered tennis story",
    "url": "https://www.atptour.com/en/news/example-story"
  }
]
```

URL matching ignores tracking parameters, fragments, trailing slashes and a leading `www`. Similar title matching is conservative. If no history file is supplied, the report explicitly says `not_available_no_history_supplied`; it does **not** claim that selected topics are new or unused. No historical archive is currently populated or automatically updated by this stage. An editor must maintain and supply that file until a reviewed content-history store is implemented.

The JSON report retains the original research records and adds the shortlist separately. The selection step is a proposal queue only; all factual, rights and human-approval gates remain unchanged.

## Persistent editorial history and approval API

Editorial shortlist proposals can now be stored in PostgreSQL, reviewed through authenticated API endpoints and tracked in an append-only decision log. This is an API-first admin backend; the repository does not yet contain a graphical editorial dashboard.

### Database setup

Apply the new migration once to the BCS database configured by `DATABASE_URL`:

    psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f database/migrations/002_editorial_topic_history.sql

If the local URL uses SQLAlchemy's `postgresql+asyncpg://` scheme, use a libpq-compatible `postgresql://` URL with the same host, database and credentials for the `psql` command. The API itself accepts the SQLAlchemy asyncpg URL.

The migration creates:

- `editorial_topic_records`: persistent source/headline identity, triage score, suggested pillar, editorial status, fact-check status, rights status, approval status and publication status.
- `editorial_topic_decisions`: append-only decision events with actor, notes, timestamp and a snapshot of the record after the decision.

Topic identity is a SHA-256 key derived from the canonical HTTPS source URL (tracking query strings and fragments are ignored), falling back to a normalized title. Re-ingesting the same topic updates research metadata and last-seen time but **does not reset** existing editorial, fact-check, rights, approval or publication decisions.

### Ingest and deduplicate against the database

Start the API after configuring `DATABASE_URL` and `AI_RESEARCH_ADMIN_TOKEN` in the local, git-ignored `.env`:

    uvicorn app.main:app --reload

Run discovery and use the persisted history to exclude previously selected or published topics:

    python scripts/research_official_tennis_news.py --max-leads 10 --selection-limit 5 --api-history

The history endpoint includes topics marked selected or published. A generated JSON shortlist can then be persisted:

    python scripts/sync_editorial_shortlist.py --report .cache/tennis-news-research.json

The sync command requires the same administrator token and the API URL configured by `EDITORIAL_API_BASE_URL` (default `http://127.0.0.1:8000`). It imports only the shortlist, not raw article bodies. Re-running it is idempotent by canonical topic identity and preserves existing decisions.

### Protected endpoints

All endpoints below require `Authorization: Bearer <AI_RESEARCH_ADMIN_TOKEN>`:

- `GET /api/v1/editorial/topics` — list topics; optional `status` and `limit` filters.
- `GET /api/v1/editorial/topics/history` — compact list of selected/published topics for duplicate avoidance.
- `POST /api/v1/editorial/topics/ingest` — persist up to 20 shortlist proposals.
- `POST /api/v1/editorial/topics/{id}/decisions` — record one editorial decision.
- `GET /api/v1/editorial/topics/{id}/decisions` — read the decision audit trail.

Supported decisions:

- `select`, `reject`, `defer` — editorial selection state.
- `mark_fact_checked` — records a human fact-check completion.
- `clear_rights` — records that media rights have been reviewed and cleared.
- `approve` — allowed only after fact-check status is verified and rights are cleared.
- `mark_published` — records an already completed publication; allowed only after fact-check, rights clearance and human approval.

The API does not publish or queue content. `mark_published` is an audit action, not an upload action. The decision log records every accepted change. The shared admin token is a single-operator gate, not multi-user identity; actor attribution remains `admin` until a proper user/authentication system is implemented. Do not expose these endpoints publicly without stronger identity, CSRF and rate-limit controls.

Database migration is not automatically applied at app startup. Until the migration has been run against the intended BCS database, the history endpoints return HTTP 503 rather than silently falling back to an in-memory or file-based store.


### Reversible end-to-end smoke test

With the API running locally and the same `DATABASE_URL` and `AI_RESEARCH_ADMIN_TOKEN` loaded from `.env`, run:

    python scripts/smoke_test_editorial_history.py

The script uses a unique synthetic URL on `example.com`, verifies authentication, initial persistence, the approval gate, fact-check and rights decisions, idempotent re-ingest, preservation of decisions and the audit log. It never calls `mark_published`, queues content or publishes. It removes its synthetic topic and cascading decision events from the configured database when finished. Do not interrupt the process during cleanup. The test requires the API and script to use the same BCS database.

## Editorial review dashboard

The first-party, same-origin review page is available at `/admin/editorial` when the FastAPI application is running. It uses the protected editorial history API and supports:

- listing and filtering persisted topics;
- opening the original HTTPS source;
- inspecting suggested angle, story direction, priority and triage score;
- recording select, defer or reject decisions;
- recording human fact-check and media-rights decisions;
- approving a topic only after both required gates are satisfied;
- reviewing the append-only decision history.

Open the page in the same browser origin as the API and enter the value of `AI_RESEARCH_ADMIN_TOKEN`. The bearer token is held only in page memory, is not written to localStorage/sessionStorage, and is cleared when Disconnect is selected or the page is closed. Use HTTPS whenever the dashboard is exposed beyond localhost. Do not expose this internal admin page publicly without an additional deployment-level access control layer.

The dashboard deliberately has no publish action. It cannot queue or upload content, and global/platform publishing switches remain disabled. Approval means editorial approval for production, not permission to publish.

