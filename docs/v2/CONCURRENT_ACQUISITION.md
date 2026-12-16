# Phase 10.3D — bounded coordinate concurrency

Opt-in wrapper over Phase 10.3C. 1–4 workers, default 3. Only missing coordinate partitions in one window are fetched concurrently. All writes, discovery and telemetry remain sequential. Shared 350 ms minimum request admission interval; per-thread persistent sessions; shared 429 cooldown. Existing storage ledger and advisory lock remain active. Never run another acquisition engine concurrently. No source data format changes. Preview by default. Live throughput and provider limits must be qualified before broad use. No publication authorization.
