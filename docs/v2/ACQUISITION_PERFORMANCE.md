# Phase 10.3C — Acquisition performance

Opt-in local-only wrapper around fast_acquisition. Stop all other acquisition processes first; its advisory lock only protects other wrapper instances. Never run migration, cleanup, or snapshot rebuilding concurrently. The existing engines and data formats are unchanged.

The wrapper uses process-local substitutions for both atomic writer bindings, the historical size function, and provider HTTP entry point. Storage totals reconcile before each incomplete race, then update on successful atomic replacement. This assumes exclusive ownership of the data directories. It checks free disk before writes and preserves the original configured caps.

A single requests.Session reuses connections, retains the 350 ms delay per attempt, observes Retry-After and stops on persistent throttling. No concurrency or increased API request rate is introduced deliberately. Existing fast-acquisition integrity checks and report format are retained. Cache validation does not establish complete provider coverage.

Preview: `python -m pipeline.v2.acquisition_performance --start 2023 --end 2026`

Qualify one incomplete race before bulk resume. Keep all data. Reports remain in `local-data/fast-acquisition.json`. The final performance counters show storage scans, writes and HTTP attempts; actual end-to-end throughput remains unmeasured.

Qualification: five isolated regression tests (budget/overwrite, symlinks, retry pacing, long cooldown, failed atomic replacement). Full local integration, live throughput, and repository lint remain pending. Phase 10.4 remains next after acquisition optimization.
