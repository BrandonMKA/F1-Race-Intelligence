# Bulk historical acquisition (opt-in)

The baseline full-telemetry engine already groups needed laps into 480-second
windows; circuit files use 300-second windows. This accelerator coalesces up to
four adjacent original telemetry windows (at most 1,800 seconds), and up to four
missing coordinate windows (at most 1,200 seconds), per driver. Requests are
filtered by session, driver and UTC boundaries. It preserves the original
writer, normalized samples, lap boundaries, compressed archive format,
coordinate partition format, shared HTTP cooldown, storage ledger and cache
validation. It does not publish data.

Bulk responses are accepted only when the identity, timestamps, row limit,
original normalizers and a three-second edge/gap heuristic pass. Otherwise the
original small request is used. The heuristic cannot establish full upstream
coverage; a dense but incomplete response could still pass. Bulk requests may
also fail or take longer. No synthetic measurements are inserted. Valid cached
coordinate partitions are not fetched; existing valid telemetry laps are reused.
The shared gate spaces request admissions at least 2.05 seconds apart to respect
the OpenF1 advertised free-tier limit of 30 requests per minute. See
https://openf1.org/ for current terms and limits. Do not run another downloader
or benchmark at the same time. The existing acquisition lock is advisory.

## Benchmark before switching

Stop the current downloader gracefully at a convenient checkpoint, confirm it
exited, and allow its last minute of requests to age out. From the prepared
repository root with the venv active:

```sh
python -m pipeline.v2.bulk_acquisition --benchmark --event 2026-13-race --driver NOR
```

This makes bounded real provider requests to compare original normalized
responses with bulk slices. It reports equality, coverage, elapsed time and
logical request counts. No archive or snapshot is written. It does create/reuse
the acquisition lock file. A sparse or unavailable trace can block the
benchmark; do not treat that as permission to relax identity validation.

Run one incomplete event with `--event EVENT --workers 3 --apply` after a
successful benchmark. Review the existing archive audit and printed bulk
statistics. Compare bulk calls plus small calls against baseline windows;
metadata and HTTP retries are separate. Then resume with `--start 2023 --end
2026 --workers 3 --archive-budget-mb 5000 --browser-budget-mb 2000
--min-free-mb 10000 --apply`. Without `--apply`, acquisition remains preview
only. Older engines remain available; do not operate them concurrently.

Offline tests exercise real telemetry and coordinate writers against simulated
provider responses, cache reuse, truncation fallback and comparison. Actual
provider limits, elapsed time, and the full dataset still require local live
qualification. No public release is authorized.
