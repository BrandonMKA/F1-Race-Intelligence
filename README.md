# F1 Race Intelligence

**A local-first motorsport data engineering and interactive analytics platform.**

Python · DuckDB · React · Vite · Recharts · Playwright · GitHub Actions

> **Project status:** Version 2 is under local release qualification. The static application and historical analysis pipeline are implemented; public deployment, data redistribution approval and complete historical telemetry coverage remain open. This is an independent educational project, not an official Formula 1 product.

## Overview

F1 Race Intelligence transforms historical race results, lap timing, car telemetry and position measurements into interactive research workspaces. Version 2 replaces the original hosted PostgreSQL/API-dependent design with a local analytical warehouse and a static, partitioned delivery architecture. The goal is to eliminate recurring infrastructure costs without sacrificing data integrity or analytical depth.

## Explore the platform

| Workspace | Capabilities |
| --- | --- |
| Race Center | Classification, pace, sectors, stint analysis and driver comparison |
| Telemetry Laboratory | Recorded speed, throttle, brake, gear and RPM; synchronized traces and estimated distance comparisons |
| Race Replay | Shared playback clock, recorded coordinates, animated timing tower, tire compounds and driver focus |
| Track Intelligence | Continuity-screened recorded trajectories and racing-line inspection |
| Strategy Laboratory | One- and two-stop scenario optimization, pit-loss sensitivity and editable assumptions |
| Predictions | Chronologically evaluated historical-form and regularized statistical models |
| Season Explorer | Race-only championship comparisons and points scenarios |
| Research | Cross-season comparisons, local notebook, saved scenarios and exports |
| Data Operations | Source coverage, integrity, storage and archive audit evidence |

Detailed workspaces require compatible recorded data for the selected event. Missing observations remain missing; replay estimates are not official live timing.

## Architecture

```mermaid
flowchart LR
    A[Historical providers] --> B[Python adapters]
    B --> C[DuckDB warehouse]
    B --> D[Local measurement archive]
    C --> E[Validated snapshot]
    D --> F[Compressed browser partitions]
    E --> G[React static application]
    F --> G
    C --> H[Offline analytics]
    H --> G
    I[Scheduled refresh candidate] --> B
    G -. Approved release only .-> J[Static hosting target]
```

### Engineering decisions

- **Transactional ingestion:** canonical event identities, deterministic replacement and coverage-regression safeguards.
- **Immutable snapshots:** per-file SHA-256 checksums, manifest validation and atomic last-good pointer updates.
- **Tiered storage:** preserve original local measurements separately from compressed, partitioned browser datasets.
- **Resumable acquisition:** reuse verified files and bound storage, retries and provider request rates. Optional acquisition accelerators require live qualification.
- **Static-first frontend:** lazy hash routes and on-demand race partitions avoid runtime provider or hosted database requests in the review architecture.
- **Recovery design:** Monday refresh target, Tuesday recovery and manual execution, subject to hosting, permissions and rollback qualification.

## Engineering evidence

The repository's [Phase 9 audit](docs/v2/PHASE_9.md), dated December 14, 2026, recorded the following local snapshot results:

| Measure | Recorded value |
| --- | ---: |
| Validated race events | 196 |
| Archived lap records | 216,270 |
| Eligible laps checked against sampling | 10,769 |
| Original samples inspected | 3,803,185 |
| Displayed samples inspected | 3,611,172 |
| Maximum observed peak-speed loss | 3 km/h |
| Target races passing local partition checks at audit time | 8 of 93 |

![Telemetry sampling audit: 3,803,185 original samples and 3,611,172 displayed samples inspected](docs/v2/telemetry-audit.svg)

These are historical review observations, not current coverage or production service guarantees. The peak-speed result does not bound error in other channels. The archive acquisition and final audit are separate workstreams.

### Model evaluation

The [offline modeling experiment](docs/v2/PHASE_7.md) refits models before each target race, using previous archived events for training. The documented evaluation through the preceding round at 2026 round 23 reported:

| Target | Metric (lower is better) | Model | Baseline |
| --- | --- | ---: | ---: |
| Finish fraction | MAE (percentage points) | 17.23 | 18.18 |
| Win | Brier score | 0.0333 | 0.0470 |
| Podium | Brier score | 0.0696 | 0.1263 |
| Points | Brier score | 0.1568 | 0.2499 |
| Recognized retirement | Brier score | 0.1120 | 0.1132 |

These retrospective estimates assume archived grid and roster information was available before the race. They are not calibrated live forecasts, significance tests or guarantees of future performance.

## Local development

The documented baseline uses Python 3.13 and Node 22. From the repository root on macOS/Linux:

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-v2.txt
python -m pytest -m "not legacy_db" -q
cd frontend
npm ci
node --test tests/*.test.mjs
npm run lint
```

For a data-backed review, follow the [data platform setup](docs/v2/DATA_PLATFORM.md) to prepare the local warehouse. With acquisition stopped and the warehouse available, run from the repository root:

```sh
python -m pipeline.v2.publish build
python -m pipeline.v2.prepare_frontend
cd frontend
npm run dev
```

If a verified snapshot is already staged, use the existing data rather than rebuilding it during acquisition. The ordinary source checkout intentionally does not contain the private historical archive. Do not publish a local review build.

## Repository map

| Path | Responsibility |
| --- | --- |
| `pipeline/v2/` | Ingestion, warehouse operations, acquisition, publication and research |
| `database/` | Database schemas |
| `frontend/` | React interface, data adapters, charts and browser tests |
| `tests/` | Python regression and integrity tests |
| `.github/workflows/` | CI and gated refresh workflows |
| `docs/v2/` | Requirements, architecture, roadmap and runbooks |

The original hosted implementation is retained during migration. Raw caches, private databases and generated snapshots remain local.

## Release and operations

The intended production architecture uses GitHub Pages and eligible GitHub Actions usage, with **$0 recurring infrastructure cost as a target**, not a verified billing outcome. Public build budgets are 250 MB preferred, 350 MB warning and 500 MB hard project limit. Public release remains blocked pending source permissions, measured storage, browser/accessibility checks, recovery qualification and owner approval.

- [Requirements](docs/v2/REQUIREMENTS.md)
- [Architecture and decisions](docs/v2/ARCHITECTURE.md)
- [Roadmap](docs/v2/ROADMAP.md)
- [Operations and recovery](docs/v2/RUNBOOK.md)
- [Technical documentation index](docs/v2/README.md)

## Data attribution and limitations

The project uses historical data accessed through [FastF1](https://docs.fastf1.dev/), [Jolpica](https://github.com/jolpica/jolpica-f1) and [OpenF1](https://openf1.org/). Provider access and software licenses do not establish permission to redistribute underlying data. No historical data license or affiliation is implied by this README. Race-only points, estimated replay timing, sampled telemetry and simplified strategy assumptions are explicitly distinguished from official results and live measurements. Public release requires source-specific rights and asset review.
