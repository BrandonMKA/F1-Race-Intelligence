# Roadmap — F1 Race Intelligence 2.0
Baseline 2026-12-14. The original planning table is historical. See the active sequence and dated ledger for current status. Requirements: [REQUIREMENTS](REQUIREMENTS.md). Design: [ARCHITECTURE](ARCHITECTURE.md). Operations: [RUNBOOK](RUNBOOK.md).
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
## Active closeout sequence · 2026-12-15

Phases 1–11, the private static stager, release audit, weekly checkpoint and acquisition accelerators already exist as local implementation candidates. Retain their evidence below. The following sequence governs new work. See [rolling delivery and storage retention](ROLLING_DELIVERY.md) for commands, measurements, risks and rollback conditions.

| Package | Implementation and next gate |
|---|---|
| A · Rolling season capabilities | Implemented and tested offline. Snapshot-derived calendar window, development research, explicit review, public preview, channel metadata, guarded links and loaders, checkpoint regression checks. No production approval. |
| B · Historical Race Center | Historical comparisons, progression and research links implemented. Direct unavailable views fall back to analysis. See F for qualification. |
| C · Storage optimization, packaging, Storage Cleanup and Retention | Compact full-window preview below 250 MB. Two missing recordings block staging. Only two verified generations. No local deletion approved or performed. |
| D · Targeted historical recovery | Partition audit and cached session reconciliation implemented. Resolve the two 2026 source conflicts and verify race numbers before any targeted recovery. |
| E · Automated rotation and weekly updates | Local generation restore, model rebuild, window preview and weekly checks implemented. Hosted input, durable restore and live rollover unqualified. Keep disabled. |
| F · Final qualification | 164 offline Python and 118 frontend tests passed. Private HTTP passed 12 browser and 28 accessibility cases. Close manual review items and repeat against an exact complete candidate. |
| G · Permissions and deployment | Technical base fingerprint compared. Redistribution, cost, recovery and exact release approval outstanding. No publication. |
| H · Legacy retirement | Local parity checked and dependency inventory recorded. Live verification and service changes deferred until after cutover and approval. |
| I · Portfolio media | Defer final media until the public site is operational. |

### Handoff for B through I

See [closeout evidence](CLOSEOUT_QUALIFICATION.md), [storage](ROLLING_DELIVERY.md) and [weekly recovery](OPERATIONS.md). Next work is D, followed by a new C preview and E restore drill. Preserve the previous state throughout. Changes remain local with no commit or PR. Earlier measurements below predate compact packaging.

### Evidence for A and the early C audit

- Current 196-race snapshot and 185-race predecessor passed checksum, coverage and recomputed summary checks. Proposed 2025–2026 detail measured 337,499,130 bytes including the fresh app and all available recordings. The dry run covered 47 eligible races and found two with no recordings. It cannot be promoted.
- The repository data roots remained at 2,520,576,052 logical bytes excluding volatile lint and test caches. Zero repository files removed or quarantined. Confirmed repeated copies still serve build, recovery and research functions. The [inventory](ROLLING_DELIVERY.md) details annual growth, remaining limits, candidate rules and source diagnostics.
- Offline Python regression ran 157 passing tests with two legacy database cases deselected and one Starlette deprecation warning. Ruff, frontend lint, 116 Node tests and isolated Vite build passed. Synthetic tests cover warehouse refresh through delivery, failed approval, rotation, missing data, lock contention, symlinks and reversible quarantine. No original snapshot was rebuilt.
- Five technical base audit checks passed. Focused Playwright checks against local static review files passed in Chromium, Firefox and WebKit at 1440 and 375 pixels with reduced motion. These used local request interception and covered blocked historical links, no detail requests, width and selected telemetry navigation. Full HTTP, accessibility, performance and hosted restore qualification remain open. No commits, deployment, hosted activation or publication authorized.

## Earlier sequence · 2026-12-14

1. WP 7.9 Track Intelligence (local candidate checked, R08–10, R15–16). Audit coordinate quality, fit observed circuits, compare traces, preserve archive navigation. Test partial data, geometry, interaction and responsive rendering.
2. Engineering and telemetry. Verify lap clocks, coordinate alignment, units and sampling error on fixtures before enabling signal maps. Document unsupported cases.
3. Strategy and models. Validate pit-window simulations against historical stints, then compare chronological predictions against baselines with leakage checks and uncertainty.
4. Research UX. Resolve driver and layout identities before cross-season comparisons. Consolidate duplicate charts, refine site-wide motion and typography, add local saved comparisons with export.
5. After acquisition finishes, reconcile event and partition coverage, inventory duplicates by checksum and test recovery before reviewed cleanup. Measure compression error and public subset sizes separately.
6. Gate Monday updates and Tuesday recovery on approved data rights, free runner limits and tested snapshot rollback. Qualify security, accessibility, performance and browser compatibility before authorized Pages release. Finish reproducible setup, case study and portfolio evidence.

## Initial next action (historical)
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

- WP 3.1 local implementation delivered: static snapshot integration, route splitting, Pages routing, visual tokens, reduced motion and adapter tests. Local qualification pending; public deployment prohibited until rights review. No commit until Phase 3 completion.

- WP 3.2 cinematic dashboard and archive explorer delivered locally; qualification pending. Archive race totals are not official championship standings. Career profiles and full TypeScript migration remain deferred. No commit until Phase 3 review.

- WP 4.1 advanced Race Center candidate: timing tower, observed pace and position, sector comparisons, tire timeline and missing-data handling. Local qualification pending; Phase 3 qualification and commit not independently verified.

- WP 4.2 candidate: local selected-lap telemetry acquisition and synchronized charts; live and browser qualification pending.

- WP 5.1 candidate: observed lap-index replay, animated rank strip and timing tower; GPS replay and local qualification pending.

- WP 5.2 candidate: bounded synchronized location windows, circuit playback and validation; live acquisition and browser qualification pending.

- WP 6.1 candidate: deterministic strategy comparison and interactive controls; browser qualification pending.

- WP 6.2 candidate: tabbed Race Center and chronological historical-form forecast; browser qualification pending.

- WP 6.3 candidate: separate season Championship Lab, archive-only cumulative points and hypothetical scenarios; browser qualification pending.

- WP 7.1 static Data Operations dashboard implementation delivered; live health and local qualification pending.

- WP 7.2 bounded local enrichment implementation candidate: opt-in acquisition, request and storage limits, local report. Integration and release qualification pending.

- Pre-release visual refinement and bounded historical backfill implementation delivered; local qualification pending.

- WP 7.5 full-race telemetry candidate: bounded windows, compressed local archive, compatible browser traces; live qualification pending.

- WP 7.7: packed telemetry candidate; local migration and one-race qualification pending before bulk backfill.

- WP 7.6: local full-race coordinate partitions; live qualification pending.

### 2026-12-14 · WP 7.9 Track Intelligence

Local implementation and Chromium review complete for the available data. [Audit, algorithm, limitations and checks](TRACK_INTELLIGENCE.md). Replaced sample density and arbitrary driver defaults with continuity checks, responsive geometry, two-driver overlays and interval measurement. Preserved Grand Prix history and Race Center links. Seven 2026 recordings checked. 85 frontend tests passed, lint and build passed, review output approximately 71 MiB. R08–10 and R15–16 have partial local evidence. Redistribution, cross-browser testing, official geometry and signal alignment remain open. No release or Git operations.

Next package is engineering analysis and clock validation. Start with read-only fixtures for lap identity, time origin, missing samples and channel units. Defer acquisition changes until the active run is confirmed finished.

### 2026-12-14 · WP 7.10 Website visual and analysis pass

Owner-directed visual work brought forward from the research UX package. [Design and metric definitions](CINEMATIC_UI.md). Redesigned the overview and navigation, added the season results matrix, interactive grid-to-classification diagram, driver and team links, season and race switching, and broader tire coverage. Corrected a reduced-motion rule that removed positioning transforms in the replay tower. No replay clock, acquisition, snapshot or storage format changes.

Local evidence for R08–10 and R16 includes 88 passing frontend tests, clean oxlint and a successful Vite build (approximately 72 MiB including local review data). Chromium review at 1440 × 940 and 390 × 844 included the main archive routes, interactive diagrams and mobile reduced motion with 22 distinct tower slots for 2026 round 23. Cross-browser and production gates remain open. Next planned work remains engineering analysis and clock validation.

### 2026-12-14 · WP 7.11 Engineering and telemetry clocks

[Telemetry methods and restrictions](TELEMETRY.md). Implemented archive lap and sector deltas, common clock checks, per-driver sector slicing, synchronized instrument and channel views, input strips, interval navigation, braking register and selected-range metrics. Local-only car samples remain separate from the production archive summary. No pipeline, warehouse, snapshot, replay or acquisition writes.

Read-only check of 180 packed lap-five records across nine 2026 races found matching durations and 178 usable sector sums. LIN round 12 and VER round 22 lacked complete splits. Chromium desktop dark and mobile light with reduced motion covered discovery, paired and solo traces, sector selection, braking jumps, channel and performance tabs, the round 22 fallback and missing files. 94 frontend tests passed, oxlint and Vite build passed, review dist approximately 72 MiB. Partial evidence for R08–10, R15–16. Absolute timestamp reconciliation, coordinate overlays and cross-browser qualification remain open.

Next package · WP 7.12 Strategy. Compare modeled pit windows across alternative stint lengths, expose sensitivity to degradation and pit-loss assumptions, test boundary cases, and distinguish historical observations from simulations. Do not infer measured pit losses from pit flags.

### 2026-12-14 · WP 7.12–7.20 local review

[Implementation, assumptions, evaluation and reproducibility](PHASE_7.md). The following packages are implemented for the available archive. Publication and source qualification remain open.

| WP | Implemented and checked | Remaining limits |
|---|---|---|
| 7.12 | Enumerated one- and two-stop windows, sensitivity, rival timing and saved plan restoration | Assumed pit loss and wear, no traffic or race control |
| 7.13 | Chronological model evaluation across 176 forecast rounds. Finish error through the round preceding 2026 R23 was 17.23 percentage points versus 18.18 for grid | Local generated file, retrospective grid assumptions, independent uncalibrated probabilities, small DNF gain |
| 7.14 | Driver form, variability, teammate record, repeat events and compounds | Name matching and known results only, no qualifying |
| 7.15 | Constructor form, contributions and comparison links | Recorded team names and race points only, no inferred lineage |
| 7.16 | Track sample playback, second marker and bend inspection | No verified historical layout, start, sectors, numbered corners or spatial telemetry overlays |
| 7.17 | Two-driver replay, keyboard controls, full screen and event navigation. Verified 22 separate tower rows after a jump | Reconstructed event timing, no race-control flags |
| 7.18 | Integrated distance comparison, five synchronized zoomed traces and stint pace trends | Distance can drift. Traffic and fuel affect observed trends |
| 7.19 | Filtered comparisons, annual charts, distributions, scatter and CSV download | Archived summaries only |
| 7.20 | Local pins, recent routes, strategies, comparisons, persistent notes and JSON export | Browser origin only, no cloud sync |

102 frontend tests and 90 offline Python tests passed. Two legacy database tests excluded. Ruff, oxlint and Vite build passed. Local review build approximately 72 MiB. Chromium checks covered desktop and mobile, both themes, reduced motion and profile widths of 320, 375 and 768 pixels. Cross-browser qualification remains open. Acquisition and staged data were left untouched.

The current sequence supersedes the earlier post-7 numbering. Phase 8 covers visual refinement and diagrams, Phase 9 audit, optimization and automation, Phase 10 release qualification and gated deployment, and Phase 11 portfolio materials. Deployment remains subject to owner authorization and review of data rights, costs, budgets and rollback.

### 2026-12-14 · Phase 8 visual refinement · 8.1 Field pace

Race Center Overview now compares the field by lap number with a pace and compound matrix. Select cells by touch or keyboard, jump to the fastest recorded time and open a driver in Pace & sectors within five laps either side. Compound colors use the existing archive palette. Missing and duplicate rows are blank.

The default baseline includes all valid times for a lap number, including pit laps and uncertain pit flags. Recorded pit flags take visual priority. The optional strict filter requires both flags explicitly false. Each median needs three times. Equal lap numbers can occur at different race times. These deltas cannot establish a race gap or isolate tire wear.

105 frontend tests passed, including three matrix tests. Oxlint, Vite build and diff checks passed. Chromium review at 1440 and 375 pixels verified 58 lap medians at 2026 R23, fixed mobile driver labels, reduced motion, keyboard selection and transfer of lap 36 to the 31–41 pace range. No data writes or deployment. Next proposed package is season and championship visualization.

### 2026-12-14 · Phase 8 visual refinement · 8.2–8.6

The current visual phase continues the field pace work above. The older portfolio and deployment items remain assigned to later phases.

| Package | Completed locally | Evidence and limits |
|---|---|---|
| 8.2 Championship playback | Animated ranking changes, scrubber, full standings and a signed points gap by round. One rival pair feeds the historical charts and hypothetical scenario. | Tested pause, round jumps, mode switching and keyboard navigation. The archive excludes sprints and championship adjustments. Playback skips absent rounds. |
| 8.3 Season comparison | Linked round selection and shared points scale for two seasons with a driver or constructor view. | Checked 2026 against 2025 and 2023. Comparing the same round number does not imply the same event or scoring system. |
| 8.4 Profiles | Interactive grid and finish plot for up to 8, 16 or 24 recent races. Select a round for per-car details and a race link. | Checked driver and constructor views. Positive positions only. Constructor marks can represent two different drivers. |
| 8.5 Home and Race Center | Browse archived podiums and open replay, strategy or telemetry. Season and race workspace URLs support browser history. | Checked earlier race, direct replay, strategy and Back. Direct links do not ensure detailed telemetry is available. |
| 8.6 Shared navigation and motion | Sections dialog, scroll progress where supported, keyboard focus and reduced-motion rules. | Chromium checks included light and dark themes, widths from 320 to 1440 pixels, phones and tablet-sized viewports. Hardware and cross-browser qualification remain open. |

107 frontend tests, oxlint and Vite build passed. See [Championship methods](CHAMPIONSHIP.md). No new dependencies, acquisition changes, snapshot rebuilds or deployment. Next is Phase 9 audit, optimization and automation. Keep acquisition protections and publication gates in force.

### 2026-12-14 · Phase 9 local implementation

[Audit evidence and limitations](PHASE_9.md) · [Weekly operations and recovery](OPERATIONS.md)

- 9.1 · Staged integrity and historical coverage. Verified 196 events, 216,270 laps and two retained snapshots. The local Operations report separates checked, partial and missing partitions. The 2023–26 scan found 8 checked races, 2 partial and 83 absent during acquisition.
- 9.2 · Storage and recovery. Inventoried 394 duplicate groups by hash, excluding repeated hard links. Rollback copies remain protected. Confirmed 10,769 eligible telemetry packs against expected display sampling. Largest sampled peak loss was 3 km/h. No data deletion or storage format changes.
- 9.3 · Browser and distribution. Added checksum verification, bounded summary reuse, development gzip and build budget enforcement. Chromium confirmed 196 compressed summary responses and zero repeat summary requests on subsequent constructor and race visits. At 320 and 1440 pixels the audit view fitted the viewport. Review build 68.55 MB.
- 9.4 · Monday refresh and Tuesday retry. Added isolated state, manual bootstrap, checksummed restore, per-race regression gates and freshness reporting. YAML parse and Bash syntax checks passed. Offline fixture verified state recovery and tamper rejection. No hosted execution or deployment.

110 frontend tests and 100 offline Python tests passed. Two legacy database tests were excluded. One existing Starlette deprecation warning remains. Targeted Ruff and Black checks, frontend lint and Vite build passed. After acquisition rerun the scan and review partial coverage before cleanup. Phase 10 covers release qualification, hosting rights, cost, rollback and browser checks. Hosted activation requires owner authorization.


### Phase 10.1 — Release inventory candidate

See [release qualification](RELEASE_QUALIFICATION.md). Added read-only build inventory, snapshot hash and identity checks, static asset references and explicit blocked release gates. Review only; no publishing or acquisition changes. Six synthetic release-audit tests and 110 existing frontend unit tests passed against exported source; full local build, Python suite and real data audit pending. Next: Phase 10.2 approved static detail delivery design and qualification.

### Phase 10.2 · Private static detail delivery

[Static delivery workflow](STATIC_DELIVERY.md). Added a separate, selected-race static review stager and relative browser indexes. Existing public build protections remain in force. Four new fixture tests and six prior release-audit tests passed; all 110 frontend unit tests passed. Actual production build, static browser tests, source authorization, hosted deployment and public storage qualification remain open. No acquisition or snapshot changes.

### Phase 10.3 · Storage planning

[Storage planning](STORAGE_PLAN.md). Added read-only validated whole-race budget selection with absent and blocked coverage reporting. No encoding changes or publication. Three new fixture tests passed; measured local storage evidence pending.

### Phase 10.4 · Private static browser qualification

Browser qualification harness delivered; execution pending. See [browser qualification](BROWSER_QUALIFICATION.md). No publication or acquisition changes.

### Phase 10.5 · Accessibility and performance qualification

Added one shared main landmark, [experience qualification](EXPERIENCE_QUALIFICATION.md), WCAG-tagged axe scans and synthetic mobile homepage budgets (R08/R09/R16). Four isolated budget tests and script syntax verified; full browser scans, build, lint and manual accessibility review pending. No deployment authorization implied.

## Phase 11.2 — Architecture documentation

- Delivered: [implementation architecture diagrams](SYSTEM_ARCHITECTURE.md).
- Evidence: schema and original repository documentation inspected; links checked.
- Pending: GitHub rendering, local integration and release qualification.

## Phase 11.3 — Portfolio case study

- Delivered: [technical portfolio case study](PORTFOLIO_CASE_STUDY.md).
- Evidence: Phase 7 and 9 evidence inspected; relative links checked.
- Pending: Owner review, final demonstration and release qualification.

## Phase 11.4 — Demonstration and release closeout

- Delivered: [demonstration and closeout guide](DEMONSTRATION.md).
- Evidence: routes and audit instructions inspected in exported source; installer tested locally.
- Pending: actual demonstration, data and release qualification, owner approval and deployment.

### Closeout: opt-in bulk acquisition accelerator

- Coalesces original telemetry and coordinate requests, with conservative
  response validation and small-window fallback. Preserves archive formats.
- Offline writer regression tests passed in a reconstructed source environment.
- Live benchmark and full acquisition qualification remain pending. See
  [BULK_ACQUISITION.md](BULK_ACQUISITION.md). No deployment authorized.

### D · Session evidence preflight (source-only continuation)

- Added [session evidence preflight](SESSION_EVIDENCE.md), reusing strict
  reconciliation and collecting bounded metadata-only provider evidence.
- Confirmed both acquisition and static-delivery number checks must be
  reconciled; do not change canonical race digests or globally renumber drivers.
- Executed 12 focused offline Python tests (10 new cases, two existing) and
  118 frontend unit tests. Full local qualification and live evidence pending.
- No real measurements were recovered, no existing acquisition modules or data
  changed, and no authorization gates opened. Next: review live evidence for
  2025 round 2 and 2026 rounds 4/16, then qualify targeted recovery before C.

### D.2 · Session reconciliation preview

See [reconciliation preview](RECONCILIATION_PREVIEW.md). Read-only evidence consistency checks against current snapshot and complete session roster; no acquisition authorization or data changes. Eighteen focused fixture tests passed in the exported source environment. Local lint and real evidence qualification pending. Writer integration remains blocked on corroborated live evidence.

### Package E — portable recovery bundle

Local checksum-pinned state/detail transport added; hosted durability and unattended detail refresh remain unqualified. See [DURABLE_BUNDLE.md](DURABLE_BUNDLE.md).

### Package E.2 — pinned durable release transport

Offline archive roundtrip and gated manual read-only release restoration rehearsal added. Hosted qualification and automatic latest-generation promotion remain pending. See [RELEASE_TRANSPORT.md](RELEASE_TRANSPORT.md).

### Package E.3 — Local recovery generation pointer

Added opt-in local atomic promotion and rollback over retained weekly candidates. Nine pointer tests passed with fixture loaders; one synthetic DuckDB integration test skipped (dependency unavailable). See [generation pointer](GENERATION_POINTER.md). Hosted promotion and weekly integration remain unqualified; no publication or pruning.

### Package E.4 — Isolated weekly measurement acquisition

Added a local opt-in new-race acquisition orchestrator using sealed checkpoint comparison, pinned detail copies, bounded bulk acquisition, archive validation and rolling-window qualification. Eight fixture tests passed; actual provider and DuckDB qualification remain pending. See [weekly detail](WEEKLY_DETAIL.md). No hosted activation, data deletion or publication.

### E.5 — Local weekly cycle integration

Connected pinned release restoration, isolated refresh, detail qualification and next recovery asset generation. Five orchestration fixture tests passed; live and hosted execution, pointer promotion, publication permission and final packaging remain outstanding. See [weekly cycle](WEEKLY_CYCLE.md).

## Package F.1 - Final interaction review

- Search keyboard focus, visible circuit zoom labels and richer accessibility diagnostics delivered. 119 frontend unit tests passed in source export; actual browser/build qualification pending. See [FINAL_INTERACTION_REVIEW.md](FINAL_INTERACTION_REVIEW.md). No publication authorized.

## Package F.2 - Workspace refinement

- Workspace fallback explanations, race loading retry and narrow controls delivered. See [WORKSPACE_REFINEMENT.md](WORKSPACE_REFINEMENT.md). Browser/build qualification pending. No publication authorized.

## Package F.3 - Final private qualification

- Consolidated fresh isolated build, audits and selected-race browser checks. See [FINAL_QUALIFICATION.md](FINAL_QUALIFICATION.md). Three new and three existing closeout tests passed; 123 frontend tests passed in the exported source. Actual local build, manual checks and full-window qualification remain pending. No publication authorized.

## Package G.2 - Manual Pages deployment gate

- Added fail-closed exact-tree verification and manual-only workflow skeleton. See [PAGES_GATE.md](PAGES_GATE.md). Seventeen targeted fixture tests passed; hosted execution, compact production audit and permissions remain blocked. No publication authorized.

## Package G.3 - Compact candidate integrity review

- Added pinned stage report and compact tree verification, preserving all publication gates. See [COMPACT_RELEASE_AUDIT.md](COMPACT_RELEASE_AUDIT.md). 14 fixture/base-audit tests passed; 1 real-stager test skipped without DuckDB. Actual staged race data, full formatting/lint and hosted qualification remain pending.

## 2026-12-15 · Rolling detail retention and race entry recovery

- **Weekly rotation implemented and tested locally.** [Rolling delivery](ROLLING_DELIVERY.md) now excludes completed historical race folders from the next weekly detail candidate while preserving historical analytics, the pinned input and rollback bundles. The report itemizes omitted bytes by race. The retention dry run found 419,420,057 bytes of historical detail across 45 races, including 254,611,641 packed bytes. It inventoried 1,289 FastF1 cache files totaling 1,199,424,750 bytes. The classification cache remains a recovery dependency. Only two verified generations exist. No source files were pruned and zero bytes were reclaimed.
- **Race entries locally reconciled.** [Reconciliation](RECONCILIATION_PREVIEW.md) now supports individually reviewed, session-bound entries in a new warehouse copy. The existing 2025 round 2 evidence and bounded Jolpica/OpenF1 checks for rounds 3–24 agreed on NOR 4 and VER 1 across 23 distinct sessions. Circuit session keys and available driver indexes matched. The ignored evidence file is `.review/rotation-entries.json`. The isolated `.review/rotation-reviewed.duckdb` (24,391,680 bytes) resolved 46 entries in memory. All 196 source digests and all result and lap rows matched the original, whose file hash was unchanged. Production data was untouched. No telemetry was downloaded. Round 1 has a cached start conflict and received no inferred change.
- **Validation.** 237 offline Python tests passed, 2 legacy DB tests deselected. Ruff and Black passed. 124 frontend tests passed, lint and Vite build passed. The obsolete static review lacked delivery metadata. A fresh compact private 2026 round 12 review passed accessibility and performance automation and 12 browser profiles across Chromium, Firefox and WebKit. After tightening client identity checks the four Chromium profiles passed again. Manual accessibility review and cross-browser verification of that final change remain open.
- **Release still blocked.** Read-only audit of the existing 47-race window verified 48,098 telemetry laps and 16,692 coordinate partitions (20 checked, 25 partial, 2 absent). The separate compact dry run measured 198,615,735 bytes before final client edits, with 35 races showing roster or window gaps. Missing 2026 rounds 4 and 16 retain start-time and country conflicts respectively. See ignored `.review/rotation-{inventory,audit,plan}.json`. The base technical fingerprint passed. Rights inventory remains unresolved. No complete compact release, production or hosted qualification, promotion or publication occurred.
- **Next.** When snapshot work is authorized, qualify a new isolated snapshot and matching model from the reviewed copy, then recover only missing verified measurements. Resolve the two session conflicts independently. Verify restoration and two distinct predecessors before owner review of exact cleanup paths. No commits, uploads, hosted activation or infrastructure changes.


## D.3 — Permanent race entry ingestion integrity

- Validate known race numbers in FastF1 results and laps before coercion or
  deduplication, and verify roster/lap agreement at warehouse preparation.
  Existing session-scoped schema, provider entry numbers and reviewed legacy
  overlays are retained; no historical rows or digests are rewritten.
- R17–R21 establish session identity, rolling physical exclusion and safe local
  retirement as permanent requirements. Permanent deletion remains disabled
  until dependencies, three validated generations, and the exact retention
  policy are qualified and approved. New public candidate exclusion is not
  equivalent to deleting the local source archive.
- Next: qualify reviewed snapshot/model and real ingestion, then integrate
  approved expired-detail cleanup with successful generation promotion.
  Source-export test evidence is recorded in DYNAMIC_ENTRIES.md.

## Package C.1 — Offline HTTP cache cold storage

- Added checksum-bound compression and restoration with acquisition locking, sidecar rejection, verified replacement and cold-cache reader guards. See [CACHE_STORAGE.md](CACHE_STORAGE.md). Eight focused fixture tests passed in the exported source environment. Actual Mac cache and full integration qualification pending. No data removed by installation. Automatic lifecycle and expired-season deletion remain pending.


## Package C.2 — Explicit expired measurement retention

- Added a snapshot- and compact-review-bound expiry plan, reversible quarantine, restore and explicitly authorized purge for known historical measurement directories. See [EXPIRED_RETENTION.md](EXPIRED_RETENTION.md). Active and predecessor windows remain protected. Actual archive qualification, automatic integration and deletion remain outstanding.


## Package C.3 — Two-season public shell (private review)

- Added a verified two-season projection with separate historical model provenance. See [TWO_SEASON_PUBLIC.md](TWO_SEASON_PUBLIC.md). Weekly/compact integration, browser qualification, and expiry execution remain outstanding.


## Package D.7 — Private targeted recovery pilot

- Added `pipeline.v2.targeted_recovery`: corrected D.4 snapshot validation, one-event explicit driver scope, isolated resumable archive copies, existing strict provider discovery and circuit acquisition, per-root 100 MB caps, advisory acquisition lock, and corrected roster audit. Four focused helper tests passed in source export; live recovery, DuckDB integration and lint remain unqualified.
- Preview: `python -m pipeline.v2.targeted_recovery --event 2025-02-race --driver NOR --driver VER --circuit`. Apply only with all acquisition/snapshot writers stopped, using `--apply --acquisition-idle`. Output in `.review/d7-recovery/2025-02-race`. Existing engines reuse matching raw laps and coordinate partitions; a changed timeline may require more partitions. Nonzero audit status means incomplete. Do not promote, delete, or accumulate multiple candidates before pilot review.
- Existing reviewed session rules remain unchanged; no new provider exception, production data mutation, publication, or deletion.


## Historical recovery — participation-aware recovery correction

- Resolve drivers from each race roster; recover missing availability and continue only independently verified isolated partial candidates. Stop on unexpected failures or failed promotion. Existing rollback safeguards are retained.
- A lap endpoint HTTP 404 may represent zero completed laps only after matching the live race classification (identity, number, finish position, status and zero laps) and verified session roster. Location acquisition remains independent; never infer absent coordinates from zero completed laps. No synthetic traces or publication exceptions.
- Local live qualification remains required. This does not authorize deletion or promotion of partial archives.


## Historical recovery — additive circuit recovery

- Pin recovery to the existing archive clock and preserve valid original coordinate bytes in private candidates. Rebuild missing partitions only; retain D.9 checks. An isolated measurement conflict during preview is reported without promoting it. No deletion or publication authorized. Live qualification remains required.


## 2026-12-16 · Package 3 — Compact recovery-object retention

Owner's actual offline rehearsal: 328 passed, 2 deselected; failed Monday preserved the seed, Tuesday promoted, independent restoration passed and duplicate Tuesday skipped. Historical expiry manifest: 419,420,057 bytes verified absent. The new [recovery-object implementation](RECOVERY_OBJECTS.md) adds lossless archive deduplication, compact checkpoint restoration, three-distinct-snapshot retention planning and explicitly approved transactional garbage collection. Actual full-size object-store rehearsal and physical savings are pending. Existing data remain untouched; publication, live providers, durable hosted promotion and the 800–950 MB local target remain open. The workflow draft is inactive.


## Package 5 - Production integration

Source integration installed: see [PACKAGE5.md](PACKAGE5.md). Website and recovery distribution remain separately blocked; drafts are inactive. Owner must complete local and live qualification before activation. No remote mutation, production deployment or recovery deletion authorized.
