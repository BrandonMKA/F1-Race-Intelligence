# F1 Race Intelligence — Demonstration and release closeout

**Phase 11.4 | Private demonstration first; public release requires approval**

This guide is a rehearsal plan, not evidence that the current build has passed. Use an already staged private static review on localhost. Do not rebuild snapshots, stage data, modify acquisition code or start competing acquisition processes while historical acquisition is active. Do not publish historical recordings or screenshots until their rights are reviewed.

## Five-minute technical demonstration

| Time | Workspace | Action and explanation |
|---|---|---|
| 0:00–0:35 | Overview | Navigate through the historical archive. Explain the move from hosted API/database to a local-first Python/DuckDB pipeline and static React client. Zero recurring hosting cost is a target, not a verified saving. |
| 0:35–1:10 | Race Center | Choose a validated race, show observed lap pace, compare two drivers, and inspect a missing-data gap if available. Distinguish official classification from inferred timing. |
| 1:10–2:00 | Replay | Play, pause, seek and follow a driver. Show the shared map/timing-tower clock, animated rows and tire compounds. Explain that location coverage and inferred timing have limitations. |
| 2:00–2:45 | Telemetry | Select two available recorded laps. Compare speed, brake, throttle and gear where present; explain sampling and alignment. Do not imply unavailable channels were recorded. |
| 2:45–3:20 | Circuits | Inspect a complete validated track representation and compare racing lines where supported. Do not equate an incomplete trajectory with surveyed circuit geometry. |
| 3:20–4:05 | Strategy and predictions | Change one strategy assumption and compare scenarios. Explain chronological evaluation and baselines. These are retrospective models, not official predictions or causal guarantees. |
| 4:05–4:35 | Research | Save a scenario or note and demonstrate local export. Do not include private notes in public evidence. |
| 4:35–5:00 | Operations | Show snapshot identity, coverage and storage. Explain checksum verification, atomic publication, rollback and the remaining release gates. |

Choose a race that actually has validated telemetry and coordinates. The example route below uses 2026-12-race, but its current coverage must be checked locally. Replace the season and event ID if needed.

## Private screenshot collection

Use a new browser profile without personal information. Open the already staged private static server at `http://127.0.0.1:4174`. The actual staged review must exist and match the candidate being tested. If it is missing, defer until acquisition has finished and follow the static delivery guide. Save screenshots **outside the repository**, for example in `~/Downloads/F1-private-demo/`. On macOS, Cmd+Shift+4 selects a screenshot region. Capture after charts and animation settle; use consistent zoom, viewport and theme. Avoid showing secrets, local paths, personal notes or browser account details.

| File name | Route (relative to localhost) | Capture goal |
|---|---|---|
| 01-overview.png | `/#/` | Archive overview, navigation and design identity |
| 02-race-pace.png | `/#/seasons/2026/races/2026-12-race?view=pace` | Two observed pace traces and inspection controls |
| 03-replay.png | `/#/seasons/2026/races/2026-12-race?view=replay` | Paused map and timing tower at a meaningful shared time |
| 04-telemetry.png | `/#/seasons/2026/races/2026-12-race?view=telemetry` | Recorded lap comparison and engineering instrumentation |
| 05-circuits.png | `/#/circuits` | Select a venue with qualified geometry |
| 06-strategy.png | `/#/seasons/2026/races/2026-12-race?view=strategy` | Assumptions and alternative strategy output |
| 07-predictions.png | `/#/seasons/2026/races/2026-12-race?view=predictions` | Historical model diagnostics and caveats |
| 08-operations.png | `/#/operations` | Coverage, snapshot and storage evidence |
| 09-mobile.png | `/#/` | 375 × 812 responsive viewport; no clipped primary controls |

Do not use an empty or failed workspace as a successful feature demonstration. Record it as a defect instead. Use synthetic or specifically approved material for public screenshots. Review rights for visible data, marks, images and artwork separately from the source-code license.

## Technical interview discussion

- **Why DuckDB?** Portable analytical queries and batch-oriented ingestion without a hosted database. Tradeoff: no general concurrent application write service.
- **Why static delivery?** A validated precomputed snapshot decouples browser use from provider availability. Tradeoff: refresh latency and storage budget.
- **How do you prevent bad updates?** Validate identities and coverage, commit warehouse changes transactionally, verify snapshot hashes and protect the last-good pointer. Hosted rollback remains subject to rehearsal.
- **How did you optimize acquisition?** Verified-cache skips, discovery reuse, incremental byte accounting, persistent connections and bounded coordinate concurrency. Discuss measured logs only; no unmeasured speedup claims.
- **How do you prevent model leakage?** Chronological evaluation against historical baselines, noting retrospective roster/grid assumptions. Explain why Brier score is not accuracy.
- **How do you handle incomplete data?** Distinguish absent records, empty windows, inferred quantities and observed measurements. No fabricated trajectories or laps.

## Release closeout — owner checklist

All boxes are intentionally unchecked. Record date, candidate fingerprint, command, report location and outcome for each item. If the candidate changes, invalidate affected evidence. Keep reports local unless approved.

### A. Data closeout (after acquisition has stopped)

- [ ] Record acquisition exit status, coverage failures and disk usage.
- [ ] Run `.venv/bin/python -m pipeline.v2.archive_audit` and review `.review/audit.json` and `.review/copies.json`. Check actual report timestamp and snapshot identity.
- [ ] Investigate incomplete sessions and identity mismatches. Retry only verified missing data with the appropriate acquisition engine; do not run competing writers.
- [ ] Independently verify expected season/calendar coverage; local partition checks alone cannot establish provider completeness.
- [ ] Preserve an independent recoverable backup before any cleanup; no deletion authorized by duplicate hashes alone.

### B. Candidate qualification

- [ ] Run Python lint and offline tests from the repository root: `.venv/bin/python -m ruff check .` and `.venv/bin/python -m pytest -m 'not legacy_db' -q`.
- [ ] From `frontend`, run `node --test tests/*.test.mjs`, `npm run lint`, and `npm run build` after acquisition stops.
- [ ] Run release audit, storage planner and static delivery using their documented commands. Confirm the actual chosen build is within the hard budget and all technical checks pass.
- [ ] Run browser and experience qualification on the current private static review; inspect reports, repair defects and rerun.
- [ ] Manually inspect desktop/mobile layout, keyboard focus, reduced motion, screen-reader interaction, map continuity and visual quality. Playwright WebKit is not actual Safari hardware.
- [ ] Run the local rollback drill and document durable independent restoration. Hosted synthetic recovery and real-state recovery are separate evidence.
- [ ] Generate and retain a deployment candidate fingerprint; ensure the exact reviewed files match before any release.

### C. Publication and owner approval

- [ ] Resolve data, derived-output, trademark and artwork permissions; review the rights inventory. Use a clearly labelled synthetic demonstration if real-data redistribution is not permitted.
- [ ] Verify repository visibility, Pages eligibility, Actions billing/quotas and backup retention; do not enable paid usage.
- [ ] Review git status and staged diffs locally. Exclude caches, datasets, screenshots, credentials and private reports. Owner controls commits, pushes and deployment.
- [ ] Approve the exact public candidate and qualify hosted recovery before enabling automation. Verify the public site over HTTPS and test rollback to a retained approved build.
- [ ] Only after replacement operation and rollback are verified, review whether legacy services can be retired; confirm backups and dependencies first.

## Supporting documentation

- [Requirements](REQUIREMENTS.md), [roadmap](ROADMAP.md), [Phase 9 audit](PHASE_9.md)
- [System architecture](SYSTEM_ARCHITECTURE.md), [portfolio case study](PORTFOLIO_CASE_STUDY.md)
- [Release qualification](RELEASE_QUALIFICATION.md), [static delivery](STATIC_DELIVERY.md), [storage plan](STORAGE_PLAN.md)
- [Browser qualification](BROWSER_QUALIFICATION.md), [experience qualification](EXPERIENCE_QUALIFICATION.md)
- [Source permissions](SOURCE_PERMISSIONS.md), [hosted recovery](HOSTED_RECOVERY.md), [deployment readiness](DEPLOYMENT_READINESS.md)

Later documentation links assume the corresponding local packages have been applied. The next development checkpoint is data and release closeout, not another documentation phase.
