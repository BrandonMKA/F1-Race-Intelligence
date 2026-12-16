# Phase 10.7 — Hosted recovery qualification

The existing v2-weekly workflow remains unchanged and gated. This package adds
an isolated synthetic rehearsal; it neither publishes nor authorizes real data.
Run `python -m pytest tests/test_rollback_drill.py -q`, then
`python -m pipeline.v2.rollback_drill --output .review/recovery-001` (new path).
Only synthetic data are created. The retained three-file checkpoint is copied
into separate candidate directories. An incomplete Monday refresh and a coverage
regression must be rejected; Tuesday recovery must succeed and a duplicate run
must skip. The original retained bytes must remain identical.

The new manually dispatched V2 synthetic recovery rehearsal workflow requires
owner approval of runner budget and the default branch. It uploads only three
synthetic files with one-day retention, downloads them, compares fingerprints,
and repeats the rehearsal. It does not enable the weekly job, set repository
variables, access providers, or deploy Pages. A same-run artifact roundtrip is
not evidence of cross-run retention or real-data recovery.

## Before hosted activation

- Review current runner/artifact pricing, repository visibility, billing limits,
  action versions and permissions; no paid runners or paid storage.
- Confirm real-data rights and attribution; keep V2_ARTIFACT_DATA_APPROVED false
  until approved. Do not upload real historical data to public artifacts.
- Keep a durable, separately approved backup outside expiring Actions artifacts.
  The weekly workflow searches only 30 successful runs and retains for 30 days;
  an expired or missing checkpoint must stop the refresh, not silently bootstrap.
- Qualify restoration of a real approved baseline in a separate runner and
  record artifact ID, SHA-256, prior/new coverage and rollback evidence.
- Review the legacy ingestion schedule before cutover. Do not enable both.
- Keep V2_ROLLBACK_TESTED false until owner accepts real recovery evidence.
- A Pages rollback is distinct from warehouse recovery: retain the last approved
  deployable revision and verify it before redeploying. No Pages job is added here.

Do not run any refresh against the active historical warehouse. The drill never
uses local-data or frontend/public/data. No owner approvals are changed.
