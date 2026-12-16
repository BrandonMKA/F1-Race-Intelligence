# Rolling delivery and storage retention

## Decision on 2026-12-15

A snapshot contains completed Race sessions with nonempty results. A schedule entry, an empty ingestion, a failed weekly refresh and the wall clock cannot advance published coverage. The latest validated result season and its previous calendar year define the proposed window. A missing intervening year stays missing. A results-only race can establish eligibility, but it cannot supply a missing recording.

| Environment | Available detail |
|---|---|
| Local Vite development | Compatible recorded races in any season, with existing identity and signal checks |
| Private static review | Only explicitly selected races and successfully validated channels |
| Public distribution candidate | All eligible races from the approved snapshot, in a new private output for release review |
| Plain Vite build | Analytics only, with no detail index |

The Python policy lives in `pipeline/v2/capabilities.py`. The stager adds a versioned `delivery` field to the served manifest, binding the profile, season list and per-feature event IDs to the source snapshot. Race partitions and their hashes stay unchanged. The client checks this field against the verified events index, blocks stale or invalid capabilities and guards data reads as well as links. A private review can deliberately include older races. Rebuild old reviews to use the new metadata. Local development must never serve as a production endpoint.

The release auditor continues to reject detail trees and injected delivery metadata in a plain build. The candidate ID covers base file hashes, snapshot and baseline IDs, detail file sizes and hashes, coverage and budget status. It identifies one technical preview. It grants no redistribution rights.

## Local procedure

Run these commands from the root, using a freshly built, audited base and a stable archive. The public preview below uses the measured predecessor only for historical comparison. For subsequent previews use the independently verified previous approved snapshot ID.

```sh
.venv/bin/python -m pipeline.v2.retention
.venv/bin/python -m pipeline.v2.static_delivery --profile public --budget-mb 500 \
  --previous-snapshot 3679bc1c973b40fc8935ba984b252783b7523f5f805d299e29507d6f5a8f0aa6
```

The first command emits JSON to stdout. The second previews the full window including indexes. Inspect missing features, roster gaps and the base audit before any approval. The default budget is 250 MB. A preview at the 500 MB cutoff measures the excess over target without dropping races. The private greedy selector in `storage_plan` is never the public selection policy.

A public-profile apply requires a new review name, a verified previous snapshot and the exact owner-reviewed preview via `--approved-candidate` and `--apply`. Missing a whole feature for any eligible race blocks staging. Partial rosters, failed windows and real observation gaps require human review. An approved stage produces only a new private directory in `.review`. The live site and last good state are never replaced here. Never publish review output.

Weekly sealing validates the source snapshot, recomputes summary analytics, compares per-race results, laps, timed laps, position, three sectors, compound, stint and pit coverage, and records proposed seasons in an atomic checkpoint. The previous checkpoint survives a failed seal. Legacy checkpoints lacking the expanded analytics inventory need offline requalification against their retained warehouse before use. Keep existing backups. Do not bootstrap past a failed restore. Coverage counts cannot establish that individual values or driver identities remain correct.

## Audit and cleanup controls

The inventory reports logical bytes, counts, largest data groups, season costs, protected databases, temporary paths, verified generations, duplicate hashes and reasons. Nested subtotals overlap. Directory traversal uses fixed repository roots and skips links and special files. Duplicate checks group independent same-size files in snapshots, staged data, builds, legacy telemetry, reviews and DuckDB backups by SHA-256. The utility avoids reading every active telemetry partition or opening databases. Allocated blocks, APFS sharing and logical file lengths can differ substantially.

The local research requirement keeps original and packed recordings across all seasons. Model training currently reads historical summaries. Original telemetry remains necessary for replay research, validation of compact representations and reproducibility. Legacy files still have a development fallback and selected circuit windows. Equivalence has not been demonstrated. Unknown temporary downloads and reports remain protected. Existing acquisition caps remain 5,000,000,000 bytes for the full archive and 2,000,000,000 for browser packs. Check remaining capacity before acquisition. Never raise a limit to work around a failed check.

Only Git-ignored, untracked obsolete Ruff version entries and redundant, unreferenced closeout logs with a referenced identical survivor can qualify. No age rule applies. A snapshot shortfall, unverified history, unsafe path, stale model, failed refresh, acquisition lock or changed plan blocks quarantine. Review the JSON list, qualify the replacement and recovery, and obtain owner approval for those exact paths first. Only then supply `--apply APPROVED_PROPOSAL_ID --qualified-snapshot CURRENT_SNAPSHOT_ID` to the retention command. These arguments attest to owner review and qualification. They are not a signature system. The command recomputes the plan and moves eligible files to a new private quarantine with a numbered map in `plan.json`. Check the saved SHA-256 and restore each numbered file to its recorded relative path only if that path remains vacant. Quarantine recovers no space. There is no automatic purge or scheduled deletion.

## Measured baseline

The audit counted 224,709 files. Project data, build, review and FastF1 roots totaled **2,520,576,052 bytes** before and after. Including volatile pytest and Ruff caches, the two readings were 2,520,597,357 and 2,520,598,486 bytes. The 1,129-byte increase came from tests and lint. Repository files removed or quarantined were zero. Repository space recovered was zero. The 429 checksum groups contain 296,274,323 repeated logical bytes across the compared roots. None qualified for removal.

| Root or nested subtotal | Logical bytes | Reason to keep |
|---|---:|---|
| cache | 1,199,424,750 | FastF1 offline reuse, including 993,562,624 bytes of HTTP SQLite cache |
| local-data | 558,875,346 | Warehouse, raw measurements, backups, reports and snapshots |
| ↳ full-telemetry | 341,833,420 | Original measurements |
| ↳ snapshots | 130,282,287 | Current and only verified predecessor plus pointer |
| frontend/telemetry-packed | 523,726,805 | Telemetry, coordinates and indexes |
| frontend/telemetry-local | 14,681,433 | Legacy comparisons and fallback |
| frontend/public | 67,988,157 | Analytics, artwork and model |
| ↳ data | 67,122,528 | Current analytics for 196 races |
| ↳ research-model.json | 440,643 | Current snapshot identity matched |
| frontend/dist | 68,554,227 | Existing base audit input, preserved in place |
| .review | 87,214,750 | Static review, recovery rehearsal and closeout evidence |
| frontend/.review | 14,519 | Browser diagnostics |
| data | 96,065 | Legacy exports |

The 24,391,680-byte warehouse, 24,391,680-byte backup, 14,954,496-byte pre-migration warehouse and 22,032,384-byte legacy database are protected. The current snapshot `72844fe2…` and prior `3679bc1c…` passed integrity and recomputed analytics checks. The latter contains 185 races and 63,159,677 bytes. A third distinct validated generation is missing. Frontend duplicates cannot fill that role. No temporary acquisition file was established as disposable.

### Growth and public projection

| Season | Local raw and packed | Results and laps per copy | Public preview traces | Replay partitions | Detail indexes per race, summed |
|---|---:|---:|---:|---:|---:|
| 2025 | 220,763,069 | 8,256,113 | 66,871,173 | 66,192,442 | 200,670 |
| 2026 | 225,377,099 | 8,312,939 | 68,607,981 | 66,857,769 | 210,153 |

Plan for roughly 221–225 MB per added season of local measurements and 8.3 MB per historical analytics copy at observed coverage. Missing drivers and races make this provisional. Additional growth depends on HTTP cache reuse, backups, models and snapshot cadence. At current size, 24 distinct uncompressed snapshot copies would add about 1.61 GB. Count generations and measure bytes after every refresh. Investigate lossless partition reuse and compressed historical JSON before approaching the warning threshold. Require a round-trip comparison and an independent restore drill before changing retention. Preserve at least the current and two previous known-good states.

The isolated production-mode build measured 68,555,980 bytes. Including all available detail and shared indexes gave **337,499,130 bytes** across 47 eligible races. This exceeds the target by 87,499,130 bytes and leaves 12,500,870 bytes before warning. The preview checked 48,098 telemetry laps and 16,692 coordinate partitions. Only 45 races had both features. The two absent events were `2026-04-race` and `2026-16-race`. Overall 35 events had at least one roster or window gap including both absent races. Missing observations may have genuine causes. No coverage was silently exchanged for size.

Saved circuit manifests recorded NOR and VER identity mismatches together in 22 races in 2023, 23 in 2024 and 23 in 2025. For example, 2025 China lists NOR 1 and VER 3 in the summary, while saved session 9998 identifies NOR 4 and VER 1. Its 18-driver manifest has real partitions. The full-roster archive audit skips incomplete windows, explaining how a zero verified count can coexist with recorded data. In 2026 China the recorded errors for ALB and NOR are HTTP 404. These observations do not establish a cause for the two absent races. Resolve identities against each session before targeted recovery. Keep full-roster qualification distinct from partition validation. No provider calls or acquisition changes were made.

## Compact preview after Package C

The earlier baseline precedes compact encoding. A second complete read-only preview using the final isolated build and the same predecessor measured **198,614,332 bytes**, down 138,884,798 bytes (41.15%) across revisions. Headroom to target is 51,385,668 bytes. This is a distribution projection. No local archive bytes were reclaimed. The preview includes 112,327,723 trace bytes, 75,383,369 coordinate bytes, 5,041,785 lap bytes, 412,263 detail index bytes and the remaining application, metadata and analytical files. See [codec evidence](CLOSEOUT_QUALIFICATION.md).

The window is still 2025–2026 with 47 eligible races, 45 having both features and 35 with roster or observation gaps. The missing features block staging even though the size passes. Recompute after recovery, keep prior known-good copies and compare the newly generated candidate ID. The blocked preview ID was `40f3476ec278b3c5284e4565df78c6104bf99b5c0f096854b610f64d699ce464`. Never approve a prior ID after changing inputs.

### Scratch cleanup on 2026-12-15

The approved cleanup covered five isolated temporary build trees outside the repository under /private/tmp. Each contained 430 generated files, no symbolic links and the preserved snapshot 72844fe2… . All five paths were verified absent after removal.

| Temporary build | Bytes before | Bytes after |
|---|---:|---:|
| race-qual.MvMBen | 68,560,684 | 0 |
| race-ui.pf3LTi | 68,561,461 | 0 |
| race-ready.DzM9CI | 68,561,672 | 0 |
| race-final.XF5XBh | 68,562,422 | 0 |
| race-tabs.YJKFqs | 68,562,563 | 0 |
| **Total** | **342,808,802** | **0** |

These were reproducible test copies created during qualification. This total measures logical file lengths. The recovered physical disk allocation was not measured. The source archive, warehouse, snapshot history, existing dist and diagnostics were retained. Subsequent qualification used a self-cleaning temporary build.

### Closing repository inventory

The measured roots grew from 2,520,598,486 to **2,543,458,091 logical bytes** across 224,862 files during B–I. Private frontend diagnostics now total 22,873,019 bytes. Qualification evidence and test caches explain the increase. The final dry run found 429 checksum groups with 296,274,323 repeated logical bytes. Zero repository files were eligible, moved or deleted and zero repository bytes were recovered. Budget for diagnostics separately from acquisition. Generate the current JSON with the retention command above.

### Weekly detail rotation, 2026-12-15

The weekly detail preview reports `omitted_detail_bytes` per historical race and `retained_detail_bytes` for the remaining input. The first completed 2027 race in a verified candidate moves the proposed window to 2026–2027. The new bundle omits the 2025 recorded laps, availability indexes and coordinate folders. All analytics remain in the snapshot. A year change alone has no effect.

The copy uses the fingerprinted inventory. Only directories matching completed historical event IDs are omitted. The worker checks retained hashes and rejects reintroduced expired folders. Failed qualification cannot replace the previous bundle. Promotion and publication remain separate approvals.

Run `.venv/bin/python -m pipeline.v2.retention` while acquisition is idle. Under `dependency_review`, the historical totals identify data for review in the staged window. They do not establish publication or deletion eligibility. Cache entries include byte counts, dependency evidence, reproducibility and prerequisites. The HTTP database supplies offline classifications to `recovery_plan.cached_results`. FastF1 can read parsed session files through `fetch_session.load_race`. Neither the normalized warehouse nor model outputs prove that the underlying provider responses can be reproduced. The quarantine command cannot move these recordings or caches. Preserve prior bundles, independent recovery, research inputs and two distinct verified snapshot predecessors before considering owner-approved removal.
