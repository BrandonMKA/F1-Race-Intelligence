# D · Session identity evidence preflight

This is a read-only recovery gate, not a downloader or correction migration.
Legacy import obtains the driver number from `dim_driver`, whereas Jolpica's
classification uses the race entry number. Both `telemetry.resolve_driver`
and `static_delivery.driver_identity` currently require an exact number match.
Changing just the acquisition number could therefore leave static delivery
blocked. Changing warehouse rows could also change race digests and invalidate
existing verified recordings. Neither operation is part of this package.

The earlier recovery report identified provisional NOR and VER conflicts in
2025 and mismatched metadata for 2026 rounds 4 and 16. The source-only export
contains no snapshot, cached provider responses or detailed recordings; their
actual present state has not been independently verified.

## Local usage

From the repository root, with the existing virtual environment active:

```sh
python -m pipeline.v2.session_evidence --event 2025-02-race \
  --event 2026-04-race --event 2026-16-race
```

Preview validates the existing snapshot and selected rolling-window events.
It does not contact a provider or change data. Before live requests, confirm
all acquisition and refresh writers are idle and allow the previous request
window to clear. `--acquisition-idle` is the operator's assertion, not an
operating-system lock. Do not run alongside other provider readers.

```sh
mkdir -p .review
python -m pipeline.v2.session_evidence --event 2025-02-race \
  --event 2026-04-race --event 2026-16-race \
  --live --acquisition-idle > .review/session-evidence.json
cat .review/session-evidence.json
```

Live mode requests only race classifications, season session listings and
candidate session rosters. Up to four events, at most twelve HTTP attempts,
sequential pacing of 2.1 seconds between request starts, bounded metadata
responses, no retries, no redirects, no credentials or paid endpoints.
A transport or HTTP failure stops further provider requests. A nonzero exit
indicates unresolved evidence; keep the report. Do not treat a failed request
as evidence that historical data does not exist.

## Interpretation

- `corroborated`: snapshot and classification UTC starts agree, the existing
  country/start-time rule yields one session, and the complete classification
  and session roster agree with the existing strict reconciliation function.
  The report provides proposed session numbers and original response hashes.
- `snapshot-date-conflict`: snapshot start is missing or differs from results.
- `session-conflict`: no unique match under the existing two-hour/country rule.
  Nearby session candidates are diagnostic only, never a relaxed match.
- `identity-conflict`: classification or driver roster failed validation.
- `provider-unavailable`, `blocked`, `not-attempted`: no recovery approval.

Every report is bound to the verified snapshot ID and, for evaluated races,
the event digest. The `acquisition_authorized` field always remains false.
The hashes are fingerprints, not signatures or publication permissions.

## Next gate

Review live evidence before designing a session-specific mapping accepted by
both acquisition and static delivery. Preserve verified recordings and the
canonical analytical snapshot; do not globally renumber drivers, relabel old
recordings, widen the matching rule, change existing digest identities, or
start a full backfill. First qualify a single confirmed missing driver's data
in an isolated candidate. For unresolved event conflicts, investigate source
metadata and document transparent availability limits. Keep full-window
publication blocked until the existing gates are satisfied.

## Evidence from the source-only continuation

Targeted offline tests (existing recovery tests and new session evidence tests)
and the 118 frontend unit tests were executed in an extracted source tree.
No live provider request, warehouse mutation, data recovery, packaging or
publication was performed here. Full Python regression, Black and Ruff were
not run because the local DuckDB/tooling environment is not included.
