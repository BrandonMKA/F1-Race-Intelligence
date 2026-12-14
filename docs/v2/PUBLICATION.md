# WP 2.2 — Static publication candidate

Build locally with `python -m pipeline.v2.publish build`. The input is the schema-2 warehouse, opened read-only. Output is `local-data/snapshots/<snapshot_id>/`, with `latest.json` pointing to the last validated candidate. Verify with `python -m pipeline.v2.publish verify <snapshot-directory>`. No deployment or Git writes occur. Do not publish these candidates until redistribution rights and attribution are checked for every source and dataset (R13). The manifest explicitly marks public release unauthorized.

## Contract
- `events.json`: stable season-round-race identifiers, session metadata, source, fetched time, row counts and measured coverage counts. Not a complete season calendar.
- `races/<id>/summary.json`: classification, fastest observed laps per driver, grid-to-finish gains (exclude grid zero), team race points and observed stint ranges. These are not yet full legacy API parity; validate against fixtures and existing API semantics before frontend migration.
- `races/<id>/laps.json`: race lap records, including explicit null measurements. An empty array means results-only coverage. No invented telemetry.
- `manifest.json`: version, deterministic content identity, generated time, race count, file checksums and sizes. No source detail diagnostics or credentials. Not a cryptographic signature.

## Reliability and budget
Candidate generation uses a consistent read transaction, checks row counts and relationships, writes to staging, verifies checksums and size, then renames the candidate and atomically updates the local pointer. Failed builds preserve the last-good pointer. Identical data reuses the existing snapshot. Keep snapshots local; remove old versions manually only after checking the pointer. 250 MB target, 350 MB warning, 500 MB hard limit on candidate data (full site budget must include assets in later CI). JSON is the first browser contract; Parquet remains an analytical/storage option pending measured need. No gzip artifacts are required; lazy loading race partitions avoids downloading all seasons. No full telemetry archive. No automatic public publishing yet.

## Qualification
Run offline tests, lint, build a local candidate and verify it. Record actual size and coverage. Source licensing, public deployment, persistent CI state, full API parity and frontend integration remain open. Commit only at the end of Phase 2 after review.
