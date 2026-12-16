# Package C.1 — offline cache cold storage

The HTTP SQLite cache is unique recovery evidence, not disposable. The existing
round-trip audit measured a potential 882,687,950-byte saving. This package adds
explicit checksum-bound compression and restoration to retention. It does not
change snapshot retention or authorize removal of historical recordings.

Stop ALL FastF1, recovery, ingestion and other cache clients before either
operation. The acquisition lock only protects cooperating processes; there is
no guarantee against arbitrary external clients. Confirm sufficient temporary
space (approximately the full decoded cache size for restoration). Run from the
repository root using the project virtual environment:

```sh
python -m pipeline.v2.retention --cache-roundtrip
python -m pipeline.v2.retention --compress-cache SHA256 --offline-confirmed
python -m pipeline.v2.retention --restore-cache SHA256 --offline-confirmed
```

Replace SHA256 with the exact approved decoded hash; the earlier report is valid
only if the source has not changed. The operation verifies both representations,
uses a same-directory temporary file, publishes without overwriting and syncs
before removing the redundant source. Repeating an interrupted operation with
both verified representations resumes it. If a crash leaves a temporary hard
link or a corrupt/conflicting copy, stop and inspect; never delete blindly.
FastF1 ingestion and the recovery planner reject a cold copy until restored.
The restore command removes the compressed representation only after verifying
its decoded replacement. Recompression requires a fresh round-trip hash if
FastF1 modifies the cache. No automatic scheduling or restore is enabled yet.

Focused fixture tests cover round trip, approval, checksum, lock, journal,
conflicting copy, interrupted copy and symbolic link rejection. Actual Mac
cache, full integration suite and formatting remain to be qualified locally.
