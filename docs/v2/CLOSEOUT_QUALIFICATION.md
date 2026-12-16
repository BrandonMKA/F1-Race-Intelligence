# Production closeout evidence · 2026-12-15

Local working tree only. The active sequence is in [ROADMAP](ROADMAP.md). No public release, repository settings, remote branches, service changes or cleanup actions were authorized.

## B · Historical analysis

`HistoricalRace.jsx` provides progression scrubbing, driver comparisons, best sectors, clean-lap medians and links into timing and cross-season research. Missing positions remain gaps. Research honors both selected drivers. Historical detail links explain the fallback and retain race context. The Race Center, navigation, replay controls, strategy labels, search and responsive table regions were adjusted for keyboard use and narrow screens. A visual pass across 14 initial workspace views in both themes revealed offscreen active workspace tabs on mobile deep links. The shared navigation hook now reveals the active tab horizontally and the suite checks its bounding box. Desktop lap cells now have a minimum 24-pixel target. The timing coverage group has an explicit role. The home page uses the smaller existing car illustration on mobile and preloads the two core indexes. Prediction input reads use the checked summary loader.

## C · Compact delivery

See [retention and baseline](ROLLING_DELIVERY.md). The public preview compresses lap partitions into binary files. The browser bounds decompression and checks the original snapshot bytes against the manifest. The Python and browser codecs support reversible millisecond and coordinate differences in gzip packs. The encoder keeps the original pack if the transformation would change values or fail to save space. The staging verifier rejects mismatched hashes and extra files. The private review profile can opt in with `--compact`. Ordinary builds remain analytics-only.

Benchmark on 2026 round 12, median of four Python decode passes including gzip and JSON. Timing is per file. The comparison starts with existing display packs, which already have reduced precision. For example, an earlier raw comparison observed a peak speed difference of three units. These codecs preserve the packed samples, with no new interpolation or accuracy claim about source measurements.

| Input | Files | Samples | Original bytes | Compact bytes | Original ms | Compact ms |
|---|---:|---:|---:|---:|---:|---:|
| Traces | 1,345 | 401,002 | 3,577,242 | 2,983,564 | 0.187 | 0.226 |
| Coordinates | 572 | 577,968 | 3,681,724 | 2,102,075 | 0.385 | 0.542 |

## D · Read-only recovery evidence

Run `.venv/bin/python -m pipeline.v2.recovery_plan` with stable local inputs. It reads cached classification literals without unpickling. Of 47 eligible events, 43 aligned on event time and classifications. The 2025 opener lacks a snapshot start. Rounds 11 and 23 in 2026 lack a unique cached comparison. For 2025 rounds 2–24 the 46 provisional differences consistently show NOR racing as 4 and VER as 1 against legacy 1 and 3. Session 9998 errors corroborate the mismatch. The legacy driver dimension joins by driver across races. A driver's permanent number can differ from the results entry number. Validate each session with provider roster, start, driver and classification before applying any mapping. Never globally renumber drivers.

The [OpenF1 2026 Race listing](https://api.openf1.org/v1/sessions?year=2026&session_name=Race) and cached results disagree. Miami session 11280 starts at 17:00 UTC on May 3 against cached 20:00, outside two hours. October 4 at 07:00 UTC session 11731 lists Bahrain and Kuala Lumpur against cached Malaysia. Preserve both conflicts and stop before downloading partitions. Direct provider requests from the local Python environment timed out. No new recording, inferred geometry, provider override or acquisition script change was made. Recheck canonical event metadata first, then request only confirmed missing observations when acquisition is idle.

Across 93 audited archive events the separate partition checks identified 32,464 validated partitions versus 8,692 driver entries in complete windows. Twenty events checked, 70 had partial coverage and three lacked recordings, including 2024 round 22 outside the proposed window. Missing observations, provider errors and identity conflicts require separate treatment. A partition pass cannot certify the whole roster.

## E · Rotation

See [weekly operations](OPERATIONS.md). Fixture tests exercise refresh, rollback, retention and failure preservation. The hosted workflow YAML parsed locally. No live provider refresh, real retained generation, artifact upload or hosted restore was run.

## F · Private qualification

Ruff and Black passed. Offline pytest passed 164 tests with two legacy database cases deselected and one Starlette test client deprecation warning. Node passed 118 tests. Frontend lint and a fresh isolated production build passed. Existing dist and data roots were left intact.

```sh
.venv/bin/python -m pipeline.v2.static_qualification --event 2026-12-race --build PATH_TO_CLEAN_BUILD
```

This serves a temporary compact single-race review on loopback with gzip and no Vite middleware. The full analytical history remains accessible. Diagnostic images and JSON stay under ignored frontend/.review. The experience report at `experience-qualification/2026-12-15T15-33-39-306Z` covered 28 cases across a dark desktop and a light phone. No automated axe violations were reported. The target size and group role findings cleared. Across the cases, 22 incomplete contrast checks and four visible-label checks on icon controls remain for manual review. Three throttled mobile LCP observations were 1,732, 1,692 and 1,744 ms with estimated gzip script transfer of 143,913 bytes. Earlier uncompressed serving measured 3,464–3,508 ms. Verify actual host compression, screen reader behavior, real devices and the complete candidate before cutover. WebKit emulation cannot establish performance on an iPhone.

All 12 cases in `browser-qualification/2026-12-15T15-34-28-540Z` passed on the final isolated build, using Chromium, Firefox and WebKit at 1440, 768, 375 and 320 pixels. The suite exercised both themes, reduced motion, keyboard search, historical unavailable links without recording reads, direct refresh, real packed lap display, the synchronized replay clock and external request blocking. During qualification a Firefox network-idle wait was unreliable on hash transitions. Independent document loads now isolate deep links and the test theme initializer runs only on HTTP pages. Runtime errors remain failures.

## G · Production gates

The isolated 68,562,592-byte analytical build passed all five technical checks and repeated fingerprint comparison. SHA-256 of its canonical file inventory was `315dbb0de8e9e5f629e52ac8307cf92d45b04ac1ef4f561d595bbb35a8b214e8`. This excludes the proposed detail delivery. Release authorization remains false. Rebuild from the reviewed tree and rerun release, rights and deployment audits on any change.

The repository was public with main as default branch when checked. [Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits) include a 1 GB published site, 100 GB monthly soft bandwidth and a ten-minute deployment timeout. Keep the stricter 500 MB project stop. [Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) distinguishes standard public runners from billable larger runners. Account settings, aggregate storage, artifact exposure, traffic, security and zero-spend safeguards need verification. See [permissions](SOURCE_PERMISSIONS.md) and [deployment readiness](DEPLOYMENT_READINESS.md). No approved full-window artifact exists. Keep publication disabled.

## H · Conditional retirement runbook

`.venv/bin/python -m pipeline.v2.legacy_parity` compared two local read-only databases. All 3,700 legacy results and 202,153 laps matched on checked keys and values across 184 legacy sessions against 196 current sessions. This includes null-aware grid, finish, points, status, lap and sector times, position, pit flags, compound and stint. It does not verify live Neon, driver numbers or every model feature.

1. After an approved replacement is serving successfully, verify actual project paths, hash refresh, DNS, TLS, data and refresh history. Drill rollback to a previously approved site and checkpoint.
2. Inventory Vercel rewrites in frontend/vercel.json, Render Uvicorn and /health in render.yaml, API dependencies and routers, DATABASE_URL consumers in pipeline/load and migration, the legacy ingest-race.yml Monday 01:00 UTC job and the CI API URL example. Check real external consumers and scheduled jobs. Preserve private configuration and credentials securely outside public outputs.
3. Obtain explicit change approval. Coordinate a writer pause, take a final consistent export, checksum and rehearse restoration independently. Repeat parity on the final migration. Archive required originals, rollback generations and service settings. Resume legacy operation on any failed check.
4. With explicit service approval, disable superseded jobs, switch traffic and monitor. Restore prior DNS, app and jobs if validation fails. Retire Vercel and Render only once traffic and external dependencies have cleared. Retire Neon last after backup recovery and the rollback period have been accepted. Confirm billing and revoke obsolete credentials only after dependencies are gone.

## I · Portfolio

Wait for the operational public site before making any portfolio screenshots, recordings, videos or README media. Private diagnostics stay local.
