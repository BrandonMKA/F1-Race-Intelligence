# Repository audit and migration assessment — WP 0.1
Date: 2026-12-14. Static inspection only; no production access, execution or source-rights verification. Recursive main tree returned non-truncated inventory (included planning docs despite prior branch isolation claim; verify branch refs before cutover). Existing runtime files were inspected on default ref. This is the implementation baseline, not a live health report.

## Current system
FastF1 -> pipeline/extract/fetch_session.py -> transform_results/transform_laps -> validate -> pipeline/load/load_race.py / PostgreSQL -> FastAPI api/routers -> React/Vite frontend. Render free backend (render.yaml), Vercel frontend (frontend/vercel.json), Neon PostgreSQL (README.me, DATABASE_URL). No actual production deployment state verified. Root README is named README.me and describes features already implemented as future work. Frontend React 19, Vite 8, Recharts 3, React Router 7, JavaScript JSX, theme support. Python workflow uses 3.13, Node 22.

## Reuse and migration matrix
| Existing area | Decision | Work package |
|---|---|---|
| pipeline/extract/fetch_session.py | Retain adapter behavior and cache concept; configurable path, explicit session/time/source metadata, fixture injection; telemetry/weather/messages currently disabled | 1.1/2.1 |
| pipeline/transform/transform_laps.py, transform_results.py | Retain normalized lap/result semantics and millisecond units; review nullability, identities, session support and fixtures | 1.1/2.1 |
| pipeline/transform/validate.py | Retain checks, fix required-column gaps (session_name, points used but not checked), add types, referential checks and coverage | 1.1/2.1 |
| database/schema.sql, indexes.sql | Preserve six-table semantics (event, driver, constructor, result, lap, pipeline_run); translate to DuckDB after dialect and identity review; do not execute destructive reset.sql | 1.2/2.1 |
| pipeline/load/* | Isolate PostgreSQL legacy adapter, implement local storage adapter and atomic upserts; no public runtime dependency | 1.2/2.1 |
| scripts/race_schedule.py, backfill_season.py, update_current_season.py | Reuse season discovery, retry and failure exit semantics; replace loaded-round SQL, completion heuristic and missing-only strategy with manifest/session identity, correction windows and explicit source readiness | 2.1/2.3 |
| api/routers/events.py, analytics.py | Preserve endpoint data contracts and SQL metric semantics for parity tests; materialize equivalent snapshots, optional local API only if useful | 2.2 |
| frontend/src/api/f1Api.js, hooks/useEventData.js | Replace mandatory API URL with static data provider; partition fetches, abort signal propagation and partial-data states | 3.1 |
| frontend/src/components, pages, App.css | Retain useful existing race dashboard, chart/table logic, formatters and theme; progressively migrate to TS and redesign, avoid unnecessary framework rewrite | 3.1–4.2 |
| frontend/src/main.jsx | Adopt HashRouter or verified equivalent Pages deep-link strategy; configure Vite project base | 3.1 |
| .github/workflows/ci.yml | Remove mandatory DATABASE_URL, offline fixtures, separate optional legacy integration, pin dependencies/actions, frontend checks | 1.1 |
| .github/workflows/ingest-race.yml | Replace DB-dependent workflow at verified cutover; Monday 06:00 ET, Tuesday recovery, manual dispatch, limited cache, published state | 2.3/8.1 |
| frontend/vercel.json, render.yaml | Keep legacy until cutover parity and backup; then retire | 8.1 |
| README.me | Replace with accurate README.md and link documentation; preserve history | 1.1/8.2 |

## Findings and risks
- Existing schedule cron 0 1 * * 1 is Monday 01:00 UTC (Sunday evening ET), contrary to daily comment. Current job requires DATABASE_URL, cache key includes run ID; unbounded succession of keys can consume cache allowance.
- CI pytest uses DATABASE_URL and tests/test_database.py checks a live PostgreSQL schema. Existing transformation tests cover millisecond conversion; API analytics tests inspected cover invalid inputs, not successful analytical parity.
- Race extractor loads results and laps only, not high-frequency telemetry, weather or messages. Existing README calls this telemetry; distinguish lap-level timing from sample-level data. Replay and telemetry lab need new datasets.
- Current loaded-round check considers existence of any results and laps sufficient; doesn't distinguish session in query or validate completeness. Current schedule approximates readiness as scheduled start + six hours, not confirmed finish; timezone fallback may treat local naive time as UTC. Revisit.
- Existing dimensions use driver code and constructor name identity; preserve legacy joins for migration but design canonical season-aware identity mapping before historical expansion. Event session key season/round/session is useful; DB-generated IDs should not become new public identifiers without mapping.
- Existing API exposes event list/detail, results, laps (limit), fastest laps, position gains, constructors and stints. Preserve semantic parity and stable URLs or document redirect/mapping; lap pagination/coverage must be explicit. Frontend currently loads all events before routes and seven requests together for each race; static per-race partitions can reduce coupling.
- Source rights, actual DB contents, historical coverage, service health, build size, runtime performance and current workflow state are unverified. No production credentials requested or exposed.

## Migration plan and gates
1. Freeze legacy behavior via fixtures and characterization tests; inventory dependencies and local commands; no live DB required for default CI.
2. If Neon accessible, owner exports read-only data and schema to ignored local storage, recording counts/checksums, nulls, key mappings and per-session coverage. Do not commit dump. If unavailable, record loss/coverage and rebuild permitted data from upstream. Never claim parity for unavailable records.
3. Define canonical local tables and migration mapping, validate unique keys, types, UTC and points/lap units; reconcile counts and sample query outputs. Keep original exports and legacy deployment intact.
4. Build deterministic versioned manifest and immutable event partitions; export existing API-equivalent result shapes, compare fixtures, measure bytes, stage/validate before publication. Decide durable incremental state mechanism (public permitted partitions or bounded state branch; do not rely on ephemeral caches).
5. Switch static frontend provider and verify routes, themes, existing charts, error states, optional local extension and data rights. Test failed refresh and rollback.
6. Publish GitHub Pages and validate manual update, Monday schedule and fallback, billing settings and portfolio link. Only then retire old services, revoke unused credentials and document rollback.
## Acceptance and next action
Static inventory and migration/reuse matrix delivered. Review gate remains open for owner review and runtime/rights verification; these carry into 1.1/1.2/2.1 and cutover. Next package 1.1: reproducible local foundation and offline test baseline; do not remove old CI or production until replacement validated.
