# Phase 10.4 — Private static browser qualification

Run against the Phase 10.2 private review, never the public distribution. The
review must contain the chosen race's telemetry and coordinates. Do not rebuild
snapshots or write acquisition data while acquisition runs. If a review does not
already exist, stage it after acquisition finishes.

From the repository root serve the existing review in a separate terminal:

```sh
python -m http.server 4174 --bind 127.0.0.1 --directory .review/static-delivery
```

From `frontend` (with its existing npm dependencies installed):

```sh
npx playwright install chromium firefox webkit
node scripts/browser-qualification.mjs / 2026-12-race all
```

The arguments are the loopback base path (trailing slash required), race ID and
browser (`all`, `chromium`, `firefox` or `webkit`). For a repository-subpath test,
serve a review at that path with a matching Vite base; the harness does not alter
build settings. Use an already staged race with both datasets. The harness
selects an eligible recorded telemetry lap from the static availability index.

Evidence: `frontend/.review/browser-qualification/<timestamp>/report.json` and
one viewport screenshot per executed profile. A browser launch failure is
blocked, not passed. An absent review or incomplete selected dataset fails the
preflight. Any failed case makes the command exit nonzero. Browser traffic to
external origins is blocked and reported. No deployment is performed.

The matrix is three browser engines by four viewport profiles. It checks route
rendering, horizontal overflow, theme switching, search dismissal, race workspace
refresh, actual telemetry pack decoding and actual replay playback. WebKit is
not the same as testing shipping Safari or iOS hardware. Viewport emulation is
not a touch-device test. The harness is not an accessibility audit, does not
prove every race is available, and does not qualify every interactive feature.
A real local browser run is required; syntax and installer checks are not release
evidence. Keep Phase 10.4 open until results and any regressions are reviewed.

## Compact review

From the repository root with a stable archive and an isolated production build, run `.venv/bin/python -m pipeline.v2.static_qualification --event 2026-12-race --build PATH_TO_BUILD`. This serves a temporary compact copy on loopback port 4174 and runs both suites. Select `--suite experience` or `--suite browser` for a targeted rerun. Use `V2_DIAGNOSTICS=1` only when workspace screenshots are needed for review. Reports and images accumulate under ignored frontend/.review. Keep the evidence private. Review the remaining manual checks before release.
