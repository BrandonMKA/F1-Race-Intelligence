# Phase 10.2 · Private static detail delivery

The standard Vite build remains protected by `buildBudget` and the Phase 10.1 release audit. Do not add local measurement archives to `public` or `dist`. This package enables a separately staged, explicitly selected, private review using existing compressed measurements and relative static URLs. It does not authorize redistribution, deployment or hosted automation.

See [current compact delivery and coverage gates](ROLLING_DELIVERY.md) for the public preview. Add `--compact` for equivalent private encoding or use the [temporary loopback harness](CLOSEOUT_QUALIFICATION.md). The original private procedure follows.

## Review procedure

From the repository root, with `.venv` active, build the application with `cd frontend && npm run build`, then return to the repository root. Do not rebuild or stage the historical snapshot while acquisition runs. Choose a race whose detail acquisition has finished (e.g. 2026-12-race).

```sh
python -m pipeline.v2.static_delivery --event 2026-12-race
python -m pipeline.v2.static_delivery --event 2026-12-race --apply
python -m http.server 4174 --bind 127.0.0.1 --directory .review/static-delivery
```

Visit http://127.0.0.1:4174/ in your local browser. Verify telemetry discovery, comparison, Replay and Track Intelligence with no Vite dev server. Stop the server with Ctrl+C. Use a different `--name` to produce another review; existing outputs are never overwritten. Repeat `--event` for several explicitly chosen races. Default 250 MB total review budget, including the base build. `--budget-mb` may be increased to 500 for review only. No downloads or acquisition writes. Keep review folders out of Git; never serve on a public interface. The regular build remains blocked for publication.

## Integrity and limitations

The stager checks the original build with Phase 10.1 technical checks, reads only recognized `.pack` paths, verifies race digest, driver identities, session consistency, numeric columns, timestamp ordering, manifest window identities and referenced coordinate files. Availability indexes reflect copied valid laps, not merely provider eligibility. A partially written circuit manifest, stale trace or missing referenced partition stops the selected review; no replacement of the existing data is attempted. Explicitly empty or failed observation windows remain gaps. Provider error details in the copied circuit manifest are replaced with generic unavailable labels. The output is assembled in a temporary sibling and renamed only after detail checksums pass. Base snapshot and archive remain unchanged. The stager reports selected coverage and total bytes, not evidence of complete historical coverage. The original build audit intentionally rejects a private review bundle containing telemetry-packed.

Production browser loaders use the same relative URLs in static and development modes. The telemetry buttons in static mode require the generated index. This package does not provide an authorized public dataset, reduce total archive size, guarantee browser decompression compatibility, or verify redistribution rights. Legacy selected-lap JSON is not staged. Public distribution, cross-browser testing, storage and rights decisions remain open.
