# Roadmap — F1 Race Intelligence 2.0
Baseline 2026-12-14. Status: planning. No implementation claimed. Requirements: [REQUIREMENTS](REQUIREMENTS.md). Design: [ARCHITECTURE](ARCHITECTURE.md). Operations: [RUNBOOK](RUNBOOK.md).
Use work packages rather than tiny steps. Each package ends with implementation, tests, documented acceptance evidence, storage report if applicable, and a progress update here. Maintain current package, blockers, decisions, commit/PR and next package. Do not move past a failed gate.
| Phase / package | Deliverables | Gate / requirements | Status |
|---|---|---|---|
| 0.1 Audit | Inventory tree, workflows, API, frontend, SQL, existing features, dependencies, source terms; preserve baseline and map migration | inventory and reuse matrix reviewed (R12,R13) | Static audit delivered; review/runtime/rights gates pending |
| 0.2 Design baseline | Requirements, architecture, data budget, roadmap, runbook | docs reviewed, decisions explicit | Proposed in planning branch |
| 1.1 Local foundation | Reproducible environment, CLI, config, lint/tests, fixtures, ignore caches | offline fixture build and clean setup (R05,R11) | Planned |
| 1.2 Migration | Export existing Neon data where available; map schema, checksum, verify parity; retain old deployment until cutover | migration and recovery verified | Planned |
| 2.1 Data platform | Source adapters, calendar/session keys, incremental ingestion, cache, raw/curated layers, DuckDB schemas | idempotency and coverage tests (R07,R13,R14) | Implementation candidate; qualification pending |
| 2.1B Multi-source acquisition | Free alternatives, reconciliation, partial coverage and provenance | offline + live qualification (R01,R07,R13,R14) | Implementation candidate; qualification pending |
| 2.2 Publication | Partitioned public snapshots, checksums, size gates, provenance, atomic build, rollback | corrupt/oversize candidate rejected (R04,R06) | Planned |
| 2.3 Automation | Monday refresh, Tuesday recovery, dispatch, concurrency, status, logs, tests | simulated failure and successful manual deployment (R03,R14) | Planned |
| 3.1 UI shell | React/TS static app, visual system, navigation, responsive charts, loading/error/empty states | Pages deep links, browser and accessibility checks (R02,R08,R09,R15,R16) | Planned |
| 3.2 Season explorer | Schedule, results, standings, driver/team profiles, historical filters, head-to-head | cross-check fixtures/source totals | Planned |
| 4.1 Race center | Lap pace, gaps, positions, pit stops, tire stints, race events and weather where available | observed vs derived metrics verified | Planned |
| 4.2 Telemetry lab | Curated driver lap overlays, speed/throttle/brake/gear, sector and corner analysis | alignment, units, compression error and budget verified | Planned |
| 5.1 Race replay | Circuit geometry, synchronized position/timing, play/pause, scrubber, speed, event markers, driver focus | interpolation labeled, keyboard and reduced motion, measured FPS and size | Planned |
| 5.2 Motion polish | Route transitions, chart reveals, animated rankings, state transitions; no scroll hijack | motion accessibility and performance tests | Planned |
| 6.1 Strategy | Tire degradation, pit loss, undercut/overcut, alternate stop timing, what-if comparisons | assumptions documented, historical validation and uncertainty | Planned |
| 6.2 Predictions | Baselines, qualifying/race probabilities, chronological backtesting, calibration, no leakage, model cards | compare baseline and report uncertainty; never promise accuracy | Planned |
| 6.3 Championship | Browser-based points scenarios and Monte Carlo where defensible | deterministic seed, scoring rules by season, scenario tests | Planned |
| 7.1 Data operations | Freshness, pipeline status, data quality, source coverage, methodology and model metrics | failed update and stale states demonstrated | Planned |
| 7.2 Optional depth | Expanded eras/telemetry, weather, safety car analysis, circuit comparisons | rights, storage, performance and usefulness gate | Conditional |
| 8.1 Production cutover | Pages deploy, portfolio link, security review, backup/rollback, billing check, retire Vercel/Neon only after verification | public URL tested and no paid dependencies (R01–R16) | Planned |
| 8.2 Portfolio release | README, architecture diagrams, demo, screenshots, technical case study, limitations and contributor guide | reproducible fresh clone and documented evidence | Planned |
## Initial next action
Review [repository audit](REPOSITORY_AUDIT.md), then 1.1 local foundation and offline fixture tests; runtime and source-rights checks remain open.
## Progress ledger
2026-12-14: Repository metadata and root requirements inspected; no full tree audit yet. Planning branch opened to preserve main. Architecture and feature scope proposed. No runtime, schedule or deployment verified.

2026-12-14: WP 0.1 static inventory and migration assessment delivered in REPOSITORY_AUDIT.md. No runtime tests or production changes; review gate pending.

- WP 1.2 migration foundation prepared; local verification pending. Commit only after phase 1 review and tests.


### Phase 1 — Infrastructure Foundation

Implementation delivered:
- Independent offline testing.
- Improved data validation.
- Optional legacy PostgreSQL integration tests.
- DuckDB migration foundation.
- Local development and migration documentation.
- CI dependency updates.

Verified evidence:
- 28 offline tests passed.
- 2 legacy database tests deselected.
- Frontend lint and production build passed.
- Local legacy DuckDB snapshot created (21 MB).

Known limitations:
- Source-to-target migration parity requires reconciliation.
- Starlette TestClient dependency deprecation warning.
- Frontend bundle-size warning deferred to Phase 3.

- WP 2.1 warehouse implementation candidate delivered: schema, legacy import, incremental refresh, transactional updates and offline tests. Local qualification pending. No production or public data changes. Commit only at Phase 2 completion.

- WP 2.1 source availability incident: 2026 round 12 timing unavailable; proposed per-round failure isolation and regression test. Local qualification and source rights remain pending.

- WP 2.1B provider candidate (2026-12-14): owner confirmed 38 offline tests passed after WP 2.1 source reliability fix; rounds 12–23 failed FastF1 timing. OpenF1 session and Jolpica result/lap probes HTTP 200. Added proposed direct/free fallback adapters, safe optional enrichment, result-only coverage and schema migration. Verify offline and real round 12 ingestion before publication; license and GitHub runner access gates remain open. No commit until Phase 2 qualification.

- WP 2.2 candidate implementation delivered: static JSON, observed analytics, versioned manifests, size and integrity checks. Qualification and source rights pending; no public release. Phase 2 commit only after review.

- WP 2.3 automation candidate delivered; six isolated offline orchestration tests passed. Local integration, CI artifact restore, licensing, billing and deployment gates pending. Workflow disabled by default; no commits until Phase 2 review.


### Phase 2 — Data Engineering Platform

Status: Locally qualified by project owner.

Completed work packages:
- WP 2.1: Permanent DuckDB data platform.
- WP 2.1B: Multi-source data acquisition.
- WP 2.2: Static dataset publication.
- WP 2.3: Automated data operations.

Delivered capabilities:
- Independent analytical warehouse.
- Historical data migration.
- Incremental ingestion and corrections.
- FastF1, Jolpica and OpenF1 provider adapters.
- Partial data coverage support.
- Transactional updates and source provenance.
- Static dataset generation and integrity validation.
- Storage budget enforcement.
- Monday refresh and Tuesday recovery orchestration.
- Last-known-good snapshot protection.

Qualification:
- Owner confirmed all 11 Phase 2 acceptance checks.

Remaining production gates:
- Public data redistribution permissions.
- GitHub Actions hosted execution verification.
- Durable approved state recovery.
- GitHub Pages deployment.

Next phase: Phase 3 — Website Foundation.
