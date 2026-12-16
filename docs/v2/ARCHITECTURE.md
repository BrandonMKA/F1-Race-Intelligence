# Architecture and engineering decisions
Status: proposed; validate against full repository inventory before implementation.
## Existing baseline
Repository public, default main. Root requirements.txt confirms FastAPI, FastF1, pandas, numpy, scipy, psycopg and pytest. Full tree and key source inspection identified README.me, frontend/package.json, .github/workflows/ingest-race.yml, database/schema.sql, and Render configuration. See [repository audit](REPOSITORY_AUDIT.md). Existing frontend is React/Vite/JSX/Recharts with theme support; migrate progressively to TypeScript. Preserve existing history and useful modules; do not delete production services until validated cutover.
## Target architecture
```mermaid
flowchart TD
 A[Permitted F1 sources] --> B[Python ingestion]
 B --> C[Local raw cache]
 C --> D[DuckDB and Parquet transforms]
 D --> E[Validation and analytics]
 E --> F[Versioned public snapshot]
 F --> G[Static React TypeScript Vite build]
 G --> H[GitHub Pages]
 I[Monday GitHub Actions] --> B
 D --> J[Local research CLI]
```
Public app uses static manifests, JSON for small aggregates, partitioned compressed data for larger sessions. DuckDB-Wasm optional only after measuring bundle and memory; charts via ECharts or lightweight SVG/Canvas. No server or secrets required for viewing. Python batch jobs run on standard Actions or locally; optional FastAPI retained only for local research if useful. Use source adapters (FastF1, Jolpica, OpenF1 only where permitted and free), canonical session IDs, UTC timestamps and documented units. Store immutable source provenance; handle corrections via deterministic upserts. Derive public subsets from local full-resolution data; do not publish data lacking redistribution rights.
## Proposed layout
frontend/ (existing location to verify), pipelines/, analytics/, tests/, schemas/, docs/, local-data/ (ignored), generated/ (ignored or narrowly tracked manifest only), .github/workflows/. Final names after audit.
## Storage budget (uncompressed deployed bytes; MB decimal)
| Category | Target MB |
|---|---:|
| Application/assets including fonts | 15 |
| Calendar/results/standings | 15 |
| Race pace/stints/pits/events | 45 |
| Selected telemetry | 65 |
| Replay frames and circuit geometry | 75 |
| Models, predictions, metadata | 15 |
| Reserve | 20 |
| Total | 250 |
CI report bytes by category, warn 350 MB, block 500 MB including all deployed files. Verify current Pages limits before launch. Keep raw telemetry outside git, partition by year/event/session, quantize only with measured error, delta encode replay frames, downsample with extrema preservation, lazy fetch, cap historical telemetry coverage and favor recent seasons/selected showcase races. Full raw archive is local and configurable. Avoid accumulating binary git history, short artifact retention, bounded caches. No paid overage; review Actions settings and quota. If budget threatened, degrade optional coverage before core summaries; show coverage honestly.
## Reliability and refresh
Monday 06:00 Eastern target; validate schedule support and DST behavior, allow manual trigger and Tuesday retry if previous expected refresh unsuccessful. Workflows run on default branch after merge. Detect latest completed session rather than assume a race each week. Use bounded retries, timeouts, concurrency lock, incremental partition rebuild, schema/uniqueness/range/referential checks, manifest checksum and staging validation. Publish coherent snapshot only after tests. Prefer last-good site on failure; status may be stale, workflow notifications and public last-success date explain freshness. Scheduled jobs can be delayed or disabled after inactivity; legitimate manifest updates may help but verify behavior, re-enable manually when necessary. No guarantee of uptime. Avoid paid runners or externally metered services.
## Design
Original motorsport command-center aesthetic, dark graphite with restrained accent colors, optional light theme later. Race dashboard with animated position ticker, SVG/Canvas circuit replay, synchronized timeline scrubber, speed controls, play/pause, driver highlighting, lap/sector transitions and contextual chart reveals. Use transform/opacity and requestAnimationFrame, avoid heavy video, respect reduced motion and pause offscreen. Never imply interpolation is measured telemetry. Navigation stays usable without animation. Prefer original graphics and permitted assets; no official branding implication.
## Decisions and alternatives
ADR-001 static-first vs VPS: static wins for $0 and reliable snapshots; no live server-side computations.
ADR-002 DuckDB/Parquet vs hosted Postgres: local/batch analytics portability; preserve migration/export path.
ADR-003 GitHub Actions vs continuously running scheduler: no always-on hosting, accept schedule delays and manual recovery.
ADR-004 React/Vite vs framework requiring runtime: static output; confirm current UI before replacing.
ADR-005 selective telemetry vs full public archive: prioritize coverage breadth for summary data and depth for curated sessions.
ADR-006 browser replay/simulation vs video: smaller assets, user control and accessible fallback.
Each ADR is proposed until audit confirms feasibility; record revisions here with date and reason.

## ADR-007 · 2026-12-15 · Snapshot-based season eligibility
[Rolling delivery and storage retention](ROLLING_DELIVERY.md) supersedes the earlier showcase selection for public detail. Preserve historical analytics across every season. Use the latest approved completed race season and its previous calendar year for public detail. Keep research archives intact and select private review events explicitly. A failed check cannot authorize rotation or cleanup. Delivery metadata belongs to the staged manifest, separate from immutable snapshot partitions.
