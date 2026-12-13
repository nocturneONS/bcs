# Evergreen tennis research pipeline

## Purpose

BetterCourtSide is not dependent on live ATP/WTA news. The primary editorial lane is evergreen short-form tennis content: tennis history, records and statistical questions, rivalries, player journeys, equipment and rules, court surfaces, and unusual tennis facts.

The first working discovery source is the English Wikipedia API. It supplies short article introductions under its article-text licensing terms. Gemini turns those bounded excerpts into research notes and candidate claims linked to source IDs. The system proposes topics for the Editorial Desk; it does not treat AI claims as verified facts.

## Current curated topic bank

The first set of research prompts includes:

- why tennis scoring uses 15, 30 and 40;
- the longest matches in tennis history;
- why Wimbledon is played on grass;
- how the four Grand Slam tournaments developed;
- how the tie-break changed tennis;
- why modern tennis balls are yellow;
- how racket materials changed the game;
- the origins of the Davis Cup;
- tennis's Olympic history;
- why clay-court tennis plays differently;
- the evolution of the serve;
- what makes a tennis rivalry historically important.

These are editorial prompts, not pre-verified claims. The runner resolves each prompt to a Wikipedia article, extracts a bounded plain-text introduction and asks the configured Gemini model for a research angle, summary, candidate claims and missing information.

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

- --limit 1..12 controls how many curated topics are researched.
- --selection-limit 1..20 controls the maximum number proposed for the review queue.
- --api-history excludes topics already selected or published in the BCS editorial history.
- --output PATH changes the report destination.

The workflow requires AI_ENABLED=true and GEMINI_API_KEY. It uses the existing allowlisted Gemini provider; no paid-model fallback is configured.

## Evidence and licensing rules

- Wikipedia is a discovery and research starting point, not the sole authority for publishable claims.
- The report records the page URL and the CC BY-SA 4.0 article-text license reference. Confirm the current license and attribution requirements on each source page.
- Adaptations of CC BY-SA text may carry share-alike obligations. Preserve attribution and license information when using or adapting text.
- The article-text license does not grant rights to photographs, videos, logos or other embedded media.
- Independently corroborate factual claims with suitable primary or reputable secondary sources before script approval.
- The Editorial Desk leaves rights_status=not_assessed, fact_check_status=pending_human_fact_check and approval_status=not_approved. The research process never clears rights or approves a topic automatically.

## Statistics from the PREDYKTOR archive

BCS already has a read-only connector for annual PREDYKTOR CSVs and can aggregate player form, surface splits, season records and match statistics. However, the current source registry explicitly blocks commercial publication and derived-statistics use for ATP, TDI, TNS, WTA API exports and legacy rows because provenance and licensing are not yet established.

Therefore, the evergreen runner does not publish or ingest numerical claims from those archives. Statistical short ideas can be planned, but any actual archive-derived number remains blocked until its source provider and commercial derived-data rights are cleared. Do not interpret access to a CSV or the ability to calculate a statistic as a license to publish it commercially.

## ATP/WTA news

The ATP/WTA news workflow remains available as an optional research lane. A 403 response from ATP must not block the evergreen workflow. Do not add bypasses, proxy rotation or scraping workarounds for a blocked site.

## Safety and publishing

All research packs remain proposals. No script is generated from Gemini claims alone, no media is downloaded, no draft is queued, and no content is published. Global and platform publishing switches remain disabled.
