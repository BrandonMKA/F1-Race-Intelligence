# Operations and contribution runbook (design)
See [Phase 9 archive review](PHASE_9.md) and [weekly operations](OPERATIONS.md) for tested offline checks and activation gates.
## Routine
Monday refresh targets 06:00 Eastern; Tuesday recovery if prior run failed; manual dispatch for backfills or corrections. Inspect Actions logs, source coverage, last success, schema and size report. No new race is valid; record successful check separately from last data change.
## Failure handling
1. Inspect failed job and upstream availability; do not publish incomplete candidates.
2. Confirm public last-good snapshot remains usable; show timestamp and stale-data guidance.
3. Retry bounded transient errors; for schema drift update adapter and fixtures; for oversize prune optional public partitions or improve compression.
4. Re-run manually after correction; verify checksums and public build. If publication faulty, redeploy last validated revision. Record incident and evidence.
5. If schedules disabled, re-enable from Actions, run manually and review inactivity behavior. Check notifications and permissions. Never promise precise scheduling.
## Cost and storage
Before launch verify GitHub Pages/Actions current usage rules, public repository eligibility and billing settings. Do not enable paid runners or storage. Monitor artifact/cache retention and published bytes. Warning 350 MB, stop 500 MB, target 250 MB. Raw caches remain local. Do not commit credentials, raw archives or private database exports.
## Source rights and safety
Maintain source attribution, permitted redistribution scope, coverage and schema; public access does not imply redistribution permission. Never place secrets in public builds. No official F1 affiliation or live-timing claims.
## Contributor workflow
Read requirements and roadmap; branch per work package; run fixture tests and relevant UI checks; include acceptance IDs, size delta, data rights and migration/rollback notes in PR. Update documentation and progress ledger. No direct destructive migration.
## Release checklist
- Requirements traceability and test evidence
- Reproducible local setup
- Validated snapshot and budget report
- Accessibility/reduced motion, browser/deep link checks
- Manual refresh and failure/rollback drills
- Billing and security settings verified
- Portfolio link tested
- Previous services retired only after parity and backup confirmation

## Rolling window and cleanup
Follow [rolling delivery and retention](ROLLING_DELIVERY.md) before qualification. Run `.venv/bin/python -m pipeline.v2.retention` for read-only JSON. Never clean up on a failed refresh. Preserve the current validated snapshot and two known-good predecessors. Public detail rotation creates a new candidate and keeps the local archive intact.

See [weekly operations](OPERATIONS.md) for the sealed checkpoint and recovery commands and [closeout qualification](CLOSEOUT_QUALIFICATION.md) for the browser procedure and conditional service retirement sequence. Keep activation disabled until the missing races, rights, budget and recovery gates are resolved.
