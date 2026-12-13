# Source and rights register — initial archive audit

Reviewed: 2026-12-13. This is an engineering provenance register, not a legal opinion or a statement that any dataset is licensed for BCS commercial use.

## Findings from the inspected PREDYKTOR files

The normalized ATP export data/archives/atp-2026.csv contains 258 rows at the inspected repository revision: 136 tagged TNS, 83 tagged TDI, 2 tagged ATP and 37 with no provider value. Its tour field contains 230 Challenger, 17 ATP and 11 Unknown rows. The normalized WTA export data/archives/wta-2026.csv contains 8 WTA 125 rows and all 8 have a blank source_provider value.

The legacy archive folders contain 60,621 match rows for 2020–2025 across ATP (16,134), WTA (14,557) and Challenger (29,930). Their row schema includes player IDs, age, hand, height, country, ranking, ranking points, seed, entry, match round and 18 serve-stat fields (nine per player). Basic serve-stat completeness is typically around 94–99% across those annual files, with some season/tour variation.

The legacy CSV files do not contain a per-row source_provider field. They are marked LEGACY_UNATTRIBUTED. Their original acquisition provenance must be documented before commercial use.

## Provider decisions

| Provider key | Evidence in PREDYKTOR | Current rights status | Commercial publication / derived statistics |
|---|---|---|---|
| ATP | scripts/archive_atp_fallback.py sets source_provider=ATP | pending_review | Blocked |
| TDI | scripts/archive_atp_results_tdi.py uses results.tennisdata.com | pending_review | Blocked |
| TNS | scripts/archive_atp_results_tns.py uses gettennisscore.com | pending_review | Blocked |
| WTA_API_UNATTRIBUTED | WTA exporter script targets api.wtatennis.com; row attribution is blank | provenance_incomplete | Blocked |
| LEGACY_UNATTRIBUTED | Legacy folders have no provider column | provenance_incomplete | Blocked |
| UNKNOWN | Missing or unregistered origin | unknown | Blocked |

No provider is approved yet. A provider can be promoted to approved only after the rights evidence is recorded and both commercial_publication_allowed and commercial_derived_statistics_allowed are explicitly set to true in config/source_registry.json.

## News discovery

ATP Tour News and WTA News are registered as editorial discovery leads. The intended first use is to record metadata, date and link, then independently verify relevant facts. Full-article republication and reuse of photographs or video are not approved by this register.

## Review checklist

For each provider, confirm in writing:

1. Whether automated collection and local storage are permitted.
2. Whether match results and factual statistics can be used in a monetized social-media video.
3. Whether derived statistics, charts and comparisons can be published.
4. Whether attribution is required and what form it must take.
5. Whether historical retention, caching and redistribution are permitted.
6. Whether rights differ by tour, competition, territory or media platform.

Keep the original contract, permission email or license URL in the registry notes before changing any approval field.
