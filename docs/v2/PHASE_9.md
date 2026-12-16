# Phase 9 · Archive review and delivery

## Local audit

From the project root run the following with the existing environment.

```sh
.venv/bin/python -m pipeline.v2.archive_audit
```

The scan reads the staged snapshot, retained snapshots, telemetry and build files. It does not open DuckDB, contact providers or write to acquisition directories. It writes ignored reports to `.review/audit.json` and `.review/copies.json`. In Vite development open `#/operations` and select Reload report after a scan. The dashboard accepts reports for the current snapshot only. Timestamps indicate scan completion. A running acquisition can change files during the scan.

The audit verifies the manifest inventory, SHA-256, staged event and summary identity, result counts, unique driver and lap keys, coverage counts and retained snapshot hashes. A failed staged integrity check stops the scan before replacing the report. Compare the completion timestamp before relying on prior results. If a retained snapshot fails or a storage limit is reached the command exits unsuccessfully after reporting the findings.

For each staged 2023–26 race the audit checks listed eligible laps against full telemetry using the existing sampling function at the declared rate. It compares the decoded pack and expected samples, then measures the loss in peak sampled speed. Coordinate checks cover driver and race identity, window counts, indices, offsets, durations and equal-length columns. Empty driver windows are distinct from missing data. A checked event can still have drivers with zero eligible laps. This scan cannot establish official calendar completeness, geometric accuracy or absolute alignment.

### Observations on December 14, 2026

- 196 races and 216,270 lap records passed the staged checks. Both retained snapshots verified. The latest pointer matched the staged snapshot.
- Of 93 target races, 8 passed local partition checks, 2 were partial and 83 had no local files at scan time. Round 1 of 2026 had 387 driver laps without matching eligibility records. Round 15 had incomplete coordinate coverage. Recheck after acquisition finishes.
- 10,769 eligible laps matched the sampling function. The scan counted 3,803,185 original and 3,611,172 displayed samples. Maximum observed peak speed loss was 3 km/h. This does not bound differences in other channels or intermediate values.
- Full telemetry occupied 42.62 MB of 5 GB and packed files 63.84 MB of 2 GB. The older browser directory used 14.68 MB separately. Logical byte counts use decimal units.
- 394 identical file groups accounted for 130.14 MB of repeated logical bytes. Size groups are compared by SHA-256 and hard links count once. Filesystem sharing can reduce actual disk use.

### Cleanup and recovery

The duplicate inventory covers immutable snapshots and staging. Shared content is expected. Treat all copies as protected during acquisition. Afterward rerun the audit, verify the staged and prior identities and rehearse recovery from an independent copy in isolation. Check the manifest and referenced paths before proposing any removal. A duplicate hash alone never authorizes removal. No cleanup or automatic pruning is scheduled.

## Browser and build

The browser verifies downloaded event, summary and lap bytes against manifest sizes and SHA-256 using Web Crypto. Serve through HTTPS or localhost. The manifest is the trust anchor. Reload after a snapshot change. Validated summaries are reused by snapshot and path with an in-memory least recently used cache limited to 256 summaries and 12 MB of source bytes. Parsed heap use can differ. Lap arrays stay outside this cache.

The local Vite server negotiates gzip for event, lap and summary JSON. No files are repacked. The estimate of 5.63 MB for 67.12 MB of staged JSON is the sum of individually compressed files at gzip level six. Hosting compression needs separate measurement. The build measures actual output including static files, reports above 250 MB, warns at 350 MB and stops at 500 MB. It rejects private data directories. Review builds still contain unapproved data. Do not distribute them.

## Weekly refresh

See [weekly operations](OPERATIONS.md). Hosted activation, delivery to a public site, provider qualification and an actual remote restore remain open.
