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
