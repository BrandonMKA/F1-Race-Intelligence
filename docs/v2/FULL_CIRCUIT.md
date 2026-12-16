# Full-race coordinate replay (local candidate)

Preview: `python -m pipeline.v2.full_circuit --event 2026-12-race`.
Acquire one event with `--budget-mb 500 --apply`. The budget is shared with packed telemetry, not a separate allowance. Valid windows are reused. The time range is derived from discovered lap starts and durations, not guaranteed to cover formation laps or incomplete final laps. Empty successful responses are cached; request failures are recorded separately. No redistribution or scheduled acquisition is authorized. Keep all previous archives. The local Vite middleware serves packed files only during development. Bulk download is deferred to WP 7.8.
