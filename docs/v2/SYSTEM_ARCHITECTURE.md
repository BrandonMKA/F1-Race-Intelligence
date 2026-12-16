# F1 Race Intelligence — System architecture

Implementation view for the V2 portfolio. This supplements the original design proposal in [ARCHITECTURE.md](ARCHITECTURE.md). Public delivery and hosted activation remain approval-gated; local acquisition coverage and release qualification are not complete by implication.

## 1. System context and trust boundaries

```mermaid
flowchart TB
  subgraph External[External providers]
    J[Jolpica]
    O[OpenF1]
    F[FastF1]
  end
  subgraph Private[Local research and batch processing]
    I[Python provider adapters]
    V[Identity and coverage validation]
    W[(DuckDB warehouse)]
    T[(Full-resolution telemetry archive)]
    P[Snapshot publisher]
    C[Packed browser measurements]
    A[Offline models and analytics]
    R[Private static review]
    I --> V --> W
    I --> T
    I --> C
    T --> C
    W --> P --> R
    W --> A --> P
    C --> R
  end
  J --> I
  O --> I
  F --> I
  R --> G{Release evidence and rights approved?}
  G -->|No| L[Local review only]
  G -.->|Yes - target only| H[GitHub Pages]
  H -.-> B[Browser]
  R --> B
```

Provider requests occur during acquisition, not during ordinary static viewing. The review build is not a public distribution entitlement. Source provenance and asset rights are independent of technical validity.

## 2. Transactional warehouse

```mermaid
erDiagram
  race_session ||--|{ race_result : logical_session_key
  race_result ||--o{ race_lap : logical_driver_key
  race_session {
    int season PK
    int round_number PK
    string session_name PK
    string event_name
    timestamp session_date
    string source
    string source_detail
    timestamp fetched_at
    string digest
    int result_count
    int lap_count
  }
  race_result {
    int season PK
    int round_number PK
    string session_name PK
    string driver_code PK
    int driver_number
    string full_name
    string constructor_name
    int grid_position
    int finish_position
    decimal points
    string status
  }
  race_lap {
    int season PK
    int round_number PK
    string session_name PK
    string driver_code PK
    int lap_number PK
    int stint_number
    string compound
    int tire_life
    int position
    bigint lap_time_ms
    bigint sector_1_ms
    bigint sector_2_ms
    bigint sector_3_ms
    boolean is_personal_best
    boolean pit_in
    boolean pit_out
  }
```

Source: [warehouse SQL](../../database/warehouse.sql). Selected fields are shown (first and last names omitted for readability). Relationships are logical, enforced by ingestion checks inside the replacement transaction, not declared SQL foreign keys. Race-only sessions; nullable measurements remain unknown. `warehouse_version` separately tracks schema version.

## 3. Ingestion and snapshot publication

```mermaid
sequenceDiagram
  participant P as Provider
  participant I as Ingestion adapter
  participant W as Warehouse
  participant S as Snapshot publisher
  participant L as Last-good pointer
  I->>P: Discover and fetch completed race
  P-->>I: Results and available lap data
  I->>I: Normalize identities, units and missing values
  I->>W: Validate and replace in transaction
  alt Invalid or prohibited coverage regression
    W-->>I: Reject candidate and retain prior session
  else Valid candidate
    W-->>I: Commit session
    S->>W: Read coherent warehouse data
    S->>S: Write partitions and checksum manifest
    S->>S: Verify staged snapshot
    S->>L: Atomically replace pointer after verification
  end
```

Code: [ingest](../../pipeline/v2/ingest.py), [warehouse](../../pipeline/v2/warehouse.py), [publish](../../pipeline/v2/publish.py). The pointer is a local snapshot publication mechanism, not a deployment. The weekly runner additionally checks coverage against prior retained state.

## 4. Detailed data and storage tiers

```mermaid
flowchart LR
  O[OpenF1 measurements] --> T[Normalized full-resolution gzip telemetry]
  T --> D[Downsample and validate]
  D --> P[Per-driver per-lap gzip column JSON]
  O --> Q[Five-minute coordinate windows]
  Q --> C[Packed circuit partitions and manifest]
  P --> B[Browser decoder]
  C --> B
  B --> V[Interactive telemetry and replay]
```

| Tier | Location | Budget / boundary |
| --- | --- | --- |
| Original normalized telemetry | `local-data/full-telemetry` | 5 GB configured local allowance |
| Packed telemetry and circuit | `frontend/telemetry-packed` | Shared 2 GB configured local allowance |
| Older traces | `frontend/telemetry-local` | Separate legacy fallback |
| Snapshot and application | `frontend/public/data`, `frontend/dist` | Public build target 250 MB, warning 350 MB, hard 500 MB |

Budgets are configuration targets, not observed sizes. Packed values preserve the sampled trace, not all original observations. Coordinate windows may have missing or empty driver data. Archive audit and storage planning precede any distribution decision. See [packed telemetry](PACKED_TELEMETRY.md), [full circuit](FULL_CIRCUIT.md), and [Phase 9 audit](PHASE_9.md).

## 5. Browser delivery and analytical semantics

```mermaid
flowchart TB
  U[Hash route and selected event] --> M[Snapshot manifest]
  M --> E[Event index and race summary]
  E --> H[Verify bytes and SHA-256]
  M --> L[Lap partition on demand]
  L --> H
  H --> A[Race analytics and season views]
  U --> D[Detailed availability index]
  D --> Z[Decode compressed trace or coordinate window]
  Z --> T[Telemetry laboratory]
  Z --> R[Replay shared playback clock]
  R --> K[Map and timing tower]
  A --> S[Strategy scenarios and historical models]
```

The static snapshot manifest is a trust anchor, not an authenticated signature. Detailed delivery in the original repository is local middleware; Phase 10.2 adds a separate private static review candidate, pending browser qualification. Missing partitions must surface as unavailable. Playback positions may be interpolated between nearby observations; ranking and lap completion can be estimates. Strategy assumptions and retrospective model probabilities are not official race outcomes. Track overlays require verified alignment. See [replay](REPLAY.md), [track intelligence](TRACK_INTELLIGENCE.md), and [predictions](PREDICTIONS.md).

## 6. Scheduled refresh and recovery

```mermaid
flowchart TD
  M[Monday 06:00 Eastern target] --> G{Owner approval gates open?}
  T[Tuesday recovery or manual trigger] --> G
  G -->|No| N[No hosted candidate job]
  G -->|Yes| R[Restore retained checkpoint]
  R --> V{Restore valid?}
  V -->|No| X[Stop and investigate]
  V -->|Yes| I[Refresh in isolated runner]
  I --> C{Snapshot and coverage pass?}
  C -->|No| F[Reject and retain previous approved state]
  C -->|Yes| A[Retain candidate checkpoint artifact]
  A --> P[Separate release review required]
  F -.-> T
```

Existing [weekly workflow](../../.github/workflows/v2-weekly.yml) and [operations contract](OPERATIONS.md) target Monday refresh with Tuesday recovery only when needed. Retained checkpoint artifacts are capped at 100 MB and expire after 30 days; an independent durable backup is still necessary. The weekly job does not deploy Pages. Hosted rehearsal and production recovery remain unverified unless documented evidence is supplied.

## 7. Engineering decision record

| Decision | Benefit | Tradeoff |
| --- | --- | --- |
| Local DuckDB rather than hosted database | Portable offline analytical state | Batch refresh and durable backup required |
| Static React/Vite rather than hosted API | No runtime service dependency | Data must be prepared and partitioned ahead of time |
| Original archive plus packed browser traces | Preserve measurements while reducing delivery size | Separate storage budgets and sampling validation |
| Atomic publication and coverage checks | Prevent partial or regressed snapshots replacing good state | Corrections reducing coverage need explicit review |
| Chronological model evaluation | Limits future-outcome leakage | Retrospective roster/grid availability assumptions remain |
| Bounded acquisition and optional accelerators | Reduce redundant work and respect provider limits | Actual throughput and concurrency require live qualification |

## Review status

This document describes the uploaded V2 baseline and the subsequent Phase 10 design additions; it is not evidence that all later installers were applied locally. No new benchmark, browser result, legal clearance, hosted run or production deployment is claimed. See [roadmap](ROADMAP.md) and [Phase 9 evidence](PHASE_9.md) for recorded checkpoints. Keep acquisition files and review data out of Git.
