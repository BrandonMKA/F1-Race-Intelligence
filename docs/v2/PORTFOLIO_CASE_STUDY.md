# F1 Race Intelligence — Engineering case study

**Independent portfolio project | Data engineering, analytical systems and frontend development**

## Executive summary

F1 Race Intelligence is a local-first platform that turns historical motorsport results, lap timing, car telemetry and position observations into interactive analytical workspaces. Version 2 addresses a practical engineering problem: how to deliver a rich analytical experience without maintaining a hosted database or application server. The architecture separates acquisition, analytical storage, validated publication and browser presentation. The target is zero recurring infrastructure cost; public deployment and its cost have not yet been verified.

## Problem and objectives

The original hosted design depended on PostgreSQL and an application API. A personal portfolio project needs a more sustainable operating model, reproducible historical data, and a useful interface even when providers are unavailable. The redesign prioritizes offline research, explicit missing-data semantics, recoverable updates, and a responsive interface. Public builds have a 250 MB preferred budget, a 350 MB warning threshold and a 500 MB hard project limit. These are design constraints, not measured hosting limits.

## Engineering approach

### 1. Build a reliable historical data pipeline

Python provider adapters normalize session identifiers, driver identities and timing units. Race results and laps are stored in DuckDB using composite keys. Candidate replacements are validated in a transaction; unexpected coverage reductions must not silently replace a usable session. The publication layer generates per-event partitions and a checksum manifest, verifies them and updates the last-good snapshot pointer atomically.

This design favors reproducibility and recovery over live streaming. Source-specific coverage differs, and a missing observation remains unknown rather than being invented.

### 2. Separate preservation from distribution

High-resolution normalized telemetry stays in a local compressed archive. Browser-oriented telemetry uses sampled, column-oriented compressed files; circuit coordinates are partitioned into time windows. Keeping these tiers separate lets the interface fetch only relevant measurements while preserving local research inputs. Subsequent acquisition packages introduce verified-cache skipping, discovery reuse, incremental storage accounting, persistent connections and bounded coordinate request concurrency. Those optimizations require live qualification; no speedup is claimed.

### 3. Deliver an interactive analytical application

React and Vite provide static, lazy-loaded hash routes. The application includes historical race summaries, driver and constructor profiles, telemetry comparisons, track inspection, race replay, strategy scenarios, historical model diagnostics and a research workspace. The replay uses a shared playback clock for its map and timing tower. Recorded trajectories and inferred timing are distinguished from official classification. The detailed static delivery package is intended for private review, not public redistribution.

### 4. Evaluate analytical models without future-outcome leakage

The historical-form and regularized statistical modeling work evaluates predictions chronologically. Each target event enters training only after its predictions have been generated. Baselines provide a reference for model error. Archived grid and roster availability remain retrospective assumptions; this is not a live forecasting service.

### 5. Design for recovery and responsible publication

The refresh design targets Monday processing and Tuesday recovery in isolated runners, retaining a prior checkpoint when a candidate fails validation. Later release packages add build fingerprinting, source-rights inventory and browser qualification harnesses. Hosted recovery, durable backup, source permissions and production deployment remain separate approval gates. A software license or free API does not establish permission to distribute underlying historical data.

## Documented results

The December 14, 2026 Phase 9 local audit recorded the following observations. These are dated results, not claims about current archive completeness.

| Measure | Recorded result |
| --- | ---: |
| Validated race events | 196 |
| Archived lap records | 216,270 |
| Eligible laps checked against sampling | 10,769 |
| Original samples inspected | 3,803,185 |
| Displayed samples inspected | 3,611,172 |
| Maximum observed peak-speed loss | 3 km/h |
| Target races passing local partition checks | 8 of 93 |

The peak-speed observation does not bound error in other channels. The audit did not establish official calendar completeness or absolute clock alignment. See [Phase 9 audit](PHASE_9.md).

### Retrospective model performance

| Target | Metric | Baseline | Model | Relative error reduction |
| --- | --- | ---: | ---: | ---: |
| Finish fraction | MAE, percentage points | 18.18 | 17.23 | 5.2% |
| Win | Brier | 0.0470 | 0.0333 | 29.1% |
| Podium | Brier | 0.1263 | 0.0696 | 44.9% |
| Points | Brier | 0.2499 | 0.1568 | 37.3% |
| Recognized retirement | Brier | 0.1132 | 0.1120 | 1.1% |

Relative reductions are calculated from the rounded values in the [Phase 7 evaluation](PHASE_7.md). The evaluation visible at 2026 round 23 covered 3,539 entries (3,439 for retirement). Baselines are simple marginal rates for probability targets and grid position for finish fraction. These are descriptive retrospective comparisons, not significance tests or guarantees of future accuracy.

## Tradeoffs and lessons

- Static delivery reduces runtime infrastructure but shifts complexity into preprocessing, versioning and validation.
- Compression and sampling help resource budgets but require fidelity checks and transparent limitations.
- Concurrency must respect shared provider pacing and storage integrity. Benchmarking matters more than theoretical worker-count speedups.
- Historical coverage, data provenance and legal permission are independent of whether the code works.
- Automated tests improve confidence, but browser behavior, accessibility, hosted recovery and real archive completeness need their own evidence.

## Current status and next steps

The local V2 architecture and analytical workspaces are implemented in the reviewed baseline. Subsequent release and acquisition installers are delivered, but their installation and live qualification must be confirmed locally. Remaining work includes complete archive coverage, measured performance, browser and accessibility qualification, source permissions, hosted rollback and an approved public release. No public deployment or retirement of the legacy services is claimed.

## Portfolio presentation copy

**Short project description:** Designed a local-first motorsport analytics platform using Python, DuckDB and React, with validated historical ingestion, compressed telemetry delivery, interactive race replay and chronological statistical model evaluation. Reworked the original hosted architecture toward a zero-recurring-cost static deployment model.

**Resume-ready bullets (select and adapt to your own contribution):**

- Developed a Python/DuckDB historical ingestion and snapshot pipeline with transactional validation, SHA-256 integrity checks and atomic publication; a documented local audit verified 196 race events and 216,270 lap records.
- Built a React analytical interface for race replay, telemetry comparisons and strategy simulation, separating full-resolution local measurements from compressed browser partitions.
- Implemented chronological model evaluation against historical baselines; the documented podium Brier score decreased from 0.1263 to 0.0696 in retrospective evaluation.

**Interview discussion:** Explain the original infrastructure constraint, why the warehouse and browser delivery tiers are separate, how a failed candidate is rejected, and what the retrospective model comparisons do and do not demonstrate. Bring an actual local demonstration and audit report rather than implying a public service is already running.

## Supporting evidence

- [System architecture](SYSTEM_ARCHITECTURE.md)
- [Requirements](REQUIREMENTS.md)
- [Data platform](DATA_PLATFORM.md)
- [Phase 7 analytical evaluation](PHASE_7.md)
- [Phase 9 archive audit](PHASE_9.md)
- [Operations contract](OPERATIONS.md)
- [Roadmap and open qualification gates](ROADMAP.md)
