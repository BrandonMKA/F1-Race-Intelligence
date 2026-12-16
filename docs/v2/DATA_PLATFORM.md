# WP 2.1 — Permanent local data platform

Status: implementation candidate; local qualification pending. Requirements R05, R07, R14. No public data redistribution, scheduled jobs, or production cutover in this package.

## Design and data contract

`local-data/warehouse.duckdb` is separate from the read-only `legacy.duckdb` archive. Schema version 1 contains `race_session`, `race_result`, `race_lap`. Keys: season, round, session name; driver code within session; lap number within driver/session. Driver names and team affiliation are session attributes rather than mutable global identities. Historical cross-season driver identity resolution is deferred. Race-only support initially; qualifying/sprints and high-frequency telemetry are later expansions. Lap timing is integer milliseconds, points decimal, session timestamp UTC or null if source timezone is unknown. Legacy IDs and pipeline-run history remain in the archive; imported session metadata includes source and timestamp of import, not a claim of original extraction time. Content hash covers normalized input in stable order, not a source signature.

## Local commands

From repository root, activate the existing venv and install `requirements-v2.txt`. Run `python -m pytest tests/test_warehouse.py -v` and the complete offline suite. No external calls in these tests.

- `python -m pipeline.v2.ingest import-legacy` imports supported races from the private archive, skips existing sessions and never modifies the archive.
- `python -m pipeline.v2.ingest inventory` shows source, rows and session coverage.
- `python -m pipeline.v2.ingest race --season 2025 --round 1` retrieves one race using the existing FastF1 adapter; only run when network/source access is appropriate.
- `python -m pipeline.v2.ingest refresh --season 2026 --correction-window 2` checks schedule readiness and imports missing races plus the last two scheduled-ready rounds. Existing schedule readiness is start + delay, not confirmed finish; validation is not proof of full timing coverage. A failed refresh exits nonzero and retains previously committed sessions. WP 2.2 must gate public publication on successful complete validation. Use `--db` before subcommand to select a separate test warehouse.
- `race --allow-shrink` is an explicit reviewed override for corrected data with fewer rows; never used by automated refresh. Row-count guards do not prove exact completeness; compare coverage and source readiness in WP 2.2/2.3.

## Integrity and limitations

A session replacement is a transaction; duplicates and invalid keys/values fail, lap drivers must exist in results, unchanged normalized inputs from the same source are skipped. Cross-table integrity is enforced by the write path rather than DuckDB foreign-key cascades; direct SQL mutations are unsupported. Imports commit per session, not as a single whole-season transaction. Existing archives are never overwritten. Legacy import uses current archived driver attributes, not guaranteed historical names/numbers. Source transformations retain legacy deduplication and null coercions, which require deeper source quality accounting before publication. No paid service needed. Source data rights remain a separate publication gate. Local cache and databases are ignored; no large dataset is added to Git.

## Acceptance

Record offline tests, lint/format checks, read-only legacy import inventory, and optionally live-source smoke test. Verify original archive remains unchanged, repeat import skips existing sessions, and no generated data is tracked. Real-source coverage and license review remain open; do not mark verified without evidence. Commit only at Phase 2 completion after review.

## Source availability incident
2026-12-14: FastF1 3.7.0 failed to load required timing for 2026 round 12. The refresh now records DataNotLoadedError as source-unavailable and continues with subsequent rounds; the CLI exits nonzero if any such failure occurred, so automated publication must not treat it as success. Existing snapshots are untouched and missing rounds remain missing. Unexpected validation/storage errors still stop the run. Root cause and data access/redistribution terms require investigation; no authentication or paid provider is assumed.

## WP 2.1B — Free historical providers and coverage

Status: implementation candidate; 38 prior offline tests passed in the owner's environment. The owner confirmed HTTP 200 for OpenF1 2026 race sessions and Jolpica round 12 results/laps (reported 1,366 timings). Detailed OpenF1 and end-to-end fallback ingestion remain to be qualified locally. No API keys, paid accounts or data publication are required.

Provider contracts:
- `--provider fastf1`: legacy detailed adapter. `--provider auto`: FastF1 first, combined fallback for recognized source unavailability. `--provider jolpica`: direct classification and lap timings. `--provider combined`: Jolpica plus optional OpenF1 sectors/stints/pit-out flags. Use direct combined for backfill to avoid repeatedly contacting the unavailable FastF1 archive. Direct alternatives use the Jolpica schedule with a conservative time-delay readiness heuristic; classification presence is required. No live feed is used.
- Jolpica pagination advances by actual timing entries, checks total/offset/session identity and per-driver completed lap coverage. Unknown tire, sector and pit flags remain null. Jolpica timing position is the provider's recorded lap position, not a continuously measured location. Results-only coverage is retained if the timing endpoint is unavailable or incomplete; invalid identities/duplicates fail closed. No fabricated rows or extrapolated measurements.
- Optional OpenF1 enrichment matches one race by country and start time within two hours, verifies driver number and abbreviation, then joins driver/lap with duration agreement within 50 ms. Adds available measured sectors, compound/stint and explicit pit-out flags; no inferred tire age, pit-in or personal-best flags. Provider errors or reconciliation problems discard the enrichment candidate. Store actual source, OpenF1 session key, enrichment count and coverage notes. Later telemetry/replay packages need their own qualified datasets.
- Requests use bounded timeouts, retry transient HTTP/network errors up to three attempts with bounded delays, sequential pacing and pagination caps. Respect service fair-use quotas; do not automate repeated full-season backfills. Jolpica published terms: https://github.com/jolpica/jolpica-f1/blob/main/TERMS.md (CC BY-NC-SA 4.0, non-commercial, attribution/share-alike). Documentation: https://github.com/jolpica/jolpica-f1/tree/main/docs and https://openf1.org/docs/. OpenF1 historical free access does not establish redistribution rights. WP 2.2 must enforce source-specific publication rights; public artifacts remain blocked until reviewed. No new datasets are committed.

Schema 2 migration: opening a V1 warehouse rebuilds session/lap tables inside a single transaction, preserving rows and validating row counts; session adds source_detail, lap_count may be zero, boolean timing flags become nullable. Back up the local warehouse before first opening with new code. Legacy archive is untouched. A less-detailed alternate provider never automatically overwrites a full legacy/FastF1 race; alternate corrections preserve existing non-null lap fields and lap keys unless a reviewed override is supplied. `results-only` and `preserved-existing` reports use exit code 2 (degraded coverage); `source-unavailable` uses exit 1; complete refresh uses 0. WP 2.2/2.3 must explicitly distinguish core classification freshness from optional timing/enrichment freshness; do not publish an unvalidated partial candidate merely because some records succeeded. Incomplete older rounds remain eligible for refresh.

Local qualification: back up `local-data/warehouse.duckdb`, run offline tests and lint, try `python -m pipeline.v2.ingest race --season 2026 --round 12 --provider combined`, inspect inventory and coverage. Then `python -m pipeline.v2.ingest refresh --season 2026 --correction-window 0 --provider combined`. Verify second run skips full races. The next package is WP 2.2 after source qualification. Source rights and runner access remain open. Commit only at Phase 2 closeout.
