# Phase 7 · Local implementation and evidence

2026-12-14. The website uses the staged archive. No network acquisition or deployment is part of this package. The generated forecast file is local and ignored. It is included in a local Vite build if present. Do not distribute that build before rights review.

## 7.12 · Strategy Laboratory

Race Center → Strategy. The archived maximum lap number sets simulation length. The model uses the median time of laps with both pit flags explicitly false when available, otherwise the manual reference. Tire offsets and linear degradation remain editable assumptions.

For a stint of n laps the solver adds n times the fresh pace plus the selected degradation rate times n(n−1)/2. Each change costs the same assumed pit loss. The first lap of each new stint is the displayed stop boundary. For the chosen tire order it enumerates every one- and two-change combination with at least one lap per stint. The two-stop chart minimizes over the second change for each candidate first change. A one-second window is a cost threshold, not a confidence interval. The slider for scenario B also moves its second stop to the minimum for that first lap. Apply copies the optimal boundaries into the editor.

Sensitivity compares independently optimized totals at 75%, 100% and 125% of each tire's assumed wear. The break-even pit loss is the difference between optimized tire-only totals because B has one additional stop. The rival experiment changes only the first stop of a copy of A and an initial gap. It compares cumulative time after both changes. Recorded first laps of observed stints are separate. There are no measured pit losses, traffic, fuel, safety car, wet tire, regulation or warm-up corrections. This optimizer estimates the cheapest modeled plan, not what would have won.

## 7.13 · Offline models and chronological validation

With the existing staged data and project venv, run from root:

```sh
.venv/bin/python -m pipeline.v2.research_model
```

This optional command verifies the staged manifest hashes for the event index and every race summary. It computes a separate ignored `frontend/public/research-model.json` from those inputs. The browser checks snapshot and race digest. The previous same-season form benchmark remains available independently. No DuckDB access, changes to source records, acquisition or hosted service are needed.

The race-start experiment assumes the final archived roster, team and grid were known before each event. The snapshot cannot establish publication time or later corrections. Race order is season and round. Input features are grid fraction (neutral 0.5 for unknown or out-of-range grids), prior driver finish fraction, last four driver results, prior constructor finish fraction and number of previous usable driver results. Historical averages include two neutral pseudo-results. Driver code and team histories reset each season. Historical labels require a valid finish and known points. Prior results include classified retirements.

After 20 warm-up races, standardize using training data alone and refit before each event. Ridge regression estimates finish fraction clipped to [0,1]. Independent regularized logistic models estimate win, podium, positive race points and recognized retirement outcomes. Fixed penalties are 5 per slope and 0.001 for the intercept. Features are shared across seasons, with no search over the test scores. Model weights indicate conditional associations. Forecasts need not sum to a prescribed field total or obey nested probability constraints. They are retrospective, uncalibrated estimates. Ten-bin reliability tables compare forecast and observed frequencies. Small samples and rare events carry substantial uncertainty.

Retirement labels use a conservative list of recognized statuses in research_model.retirement. Finished and lapped statuses are negatives. Unknown reasons, DNS and DSQ are excluded from this target. A DNF may reflect a collision. Mechanical failure cannot be inferred. Unavailable qualifying sessions, weather, safety cars and pit losses are excluded. Stint trends below address pace changes without attributing them solely to wear.

Each dashboard shows cumulative out-of-sample diagnostics through the preceding archived round. The target event enters training only after all its entries are forecast. For the 196-race local review snapshot, 176 rounds had forecasts. Earlier tests visible at round 23 of 2026 yielded the following. Lower is better.

| Target | Metric | Entries | Model | Baseline |
|---|---|---:|---:|---:|
| Finish fraction | MAE, percentage points | 3,539 | 17.23 | 18.18 grid |
| Win | Brier | 3,539 | 0.0333 | 0.0470 prior rate |
| Podium | Brier | 3,539 | 0.0696 | 0.1263 prior rate |
| Points | Brier | 3,539 | 0.1568 | 0.2499 prior rate |
| DNF | Brier | 3,439 | 0.1120 | 0.1132 prior rate |

These are descriptive results for this archive. The probability baselines are simple marginal rates. No significance or future accuracy claim follows. In particular the DNF improvement is small.

## 7.14–7.15 · Profiles

Open a driver or constructor, then select a season or all years. Recent results, mean grid gain, population deviation of positive finishes, recognized DNF share, best observed lap gap, repeated Grand Prix performance and recorded compound counts use the current selection. Driver teammate duels require the same recorded constructor and race with positive finish positions. Constructor contribution uses known race points. Each car contributes its own result. No sprint or title adjustments. Matching normalized names can split aliases or merge namesakes. No unverified lineage or qualifying comparison is substituted.

## 7.16–7.17 · Track and replay

The circuit inspector keeps raw records in the selected window alongside the detected pass. Play advances recorded samples at a nominal 4×. The second marker uses the reference sample's window time with linear interpolation between neighbors at most one second apart. The secondary pass outline can cover a different portion of that window. Path length is a sum of straight chords in provider units. Bends are absolute heading changes over four samples on each side with thresholds of 15° and 45°. Spacing depends on sampling and car speed. They do not identify corners. See [Track Intelligence](TRACK_INTELLIGENCE.md).

Full replay uses the continuity-screened pass for the reference when available. Map and sliding tower retain a single clock. Select a row to focus, choose a second driver, and navigate estimated pit, tire or rank events. The timeline and most recent completed-lap P1 use consecutive lap-duration reconstruction. They cannot establish an instantaneous race leader, overtake or event time. Tire life and sector times display only recorded values. The panel accepts Space, left/right arrows and F when it has focus. Full screen uses the native browser feature with an expanded layout fallback.

The archive still lacks validated survey and layout identifiers, verified start and sector anchors, numbered corners, race-control flags and independent absolute car-sample alignment. No speed, brake, throttle or gear map has been inferred from coordinate density. No year inherits another event's path.

## 7.18 · Telemetry

Race Center → Telemetry. Select Channels to toggle traces and zoom to 2× or 4× with shared scrolling. Distance starts at the later first sample when both starts are within one second of the selected origin. Integrate speed in m/s by trapezoids from that common elapsed instant. Stop each series at the first nonpositive or missing speed, interval over one second or end of trace. Require at least 50 m in common. Interpolate elapsed time and speed at 201 equally spaced distances up to the shorter integral. Positive B−A time means B took longer to reach the same estimated travel distance. Integrals drift and can represent different physical locations. Never treat this as verified track position.

Stint consistency requires four timed rows from the same driver, compound and stint with both pit flags explicitly false. It reports a least-squares lap time slope in seconds per lap, mean and population deviation. Fuel burn, traffic and interruptions confound tire degradation. [Lap review methods](TELEMETRY.md) still apply.

## 7.19–7.20 · Research and local notebook

Research loads only archived summaries in batches of six. Choose two drivers or constructors, an inclusive season range, a Grand Prix name and a metric. Annual values, finish bins, grid-to-finish scatter and Pearson correlation exclude missing pairs as indicated. No coefficient is shown for constant variables. A Grand Prix name is not proof of unchanged layout. Speed comparisons use the best observed lap relative to that race's best lap. CSV exports selected entry rows. Best times are in milliseconds and pace gaps are percentages.

Pins, six recent routes, explicit comparison saves, strategy configurations and saved notes use the current browser origin under `ri-research-v1`. Nothing is uploaded. Strategy plans reopen only for matching race paths and digests. A comparison reapplies its filters to the current archive. Save notes before navigating. JSON export includes the notebook, filters and saved assumptions. Changing origin or clearing browser storage can make these records unavailable. No cloud sync or import is implemented.
