# Track Intelligence · WP 7.9 · 2026-12-14

Open `#/circuits` in the frontend Vite development server. The newest indexed recording opens first. Select a race or search the Grand Prix archive for event history. A Grand Prix name is a discovery key only. Each season selection loads its own event and digest. The current recordings cannot establish a multi-year layout change.

## Audit

The previous page selected the first ready driver and time window. Ready only meant nonempty. Las Vegas 2026 ALB window zero contains 1,127 positions at the same location. Five-minute windows can also combine several passes, pit visits and gaps. Session extrema, a fixed 760 × 400 SVG and a 450 px height cap wasted space on tall traces. The old projection already applied a uniform scale. Density counted samples and could emphasize stationary time.

The read-only review found the following existing paths. Outside the circuit workspace these findings are code and utility test evidence only.

- App routes and SiteHeader connect HomePage/RaceDiscovery, SeasonPage/ChampionshipLab, GlobalSearch, archive profiles and OperationsPage. Championship points use archived races. Driver identity and constructor lineups still depend on recorded names. Operations metrics describe a snapshot.
- RaceDashboard mounts pace and sector analysis, strategy scenarios, TelemetryLab with CarInstrument and EngineeringAnalysis, UnifiedReplay and PredictionLab. The model uses prior classifications. Strategy assumptions and model performance still require independent validation.
- FullCircuitReplay uses one time for positions, inferred timing and events, a follow camera, stable driver slots, team colors and row-mounted tires. Classification is separate from observation availability. Lap-only mode uses sliding rows. Browser frame pacing, classification accuracy and complete race coverage remain unqualified.
- historical_acquisition orchestrates local telemetry and circuit acquisition and evaluates reports. It was neither started nor modified for this work. Process status was unavailable. No warehouse, snapshot, partition or report writes were requested.

## Geometry and interaction

The development middleware lists event IDs with a circuit manifest. Reload to discover newly written manifests. Presence does not guarantee useful coverage. Production builds show race history only. All coordinates stay outside the public bundle.

The browser validates schema, event, digest, session, window, driver and column consistency. It reads up to four partitions concurrently for the selected window. Each candidate is a continuous series of observed points. A gap over one second or step over 6.5% of session diagonal breaks a run. A candidate needs at least 60 steps and 40 seconds, 85% of both session extents, path length 1.9–4.5 diagonals, a return within 0.9% of the diagonal and heading cosine above 0.6. Search is bounded to 2,000 steps. Among qualifying returns the smallest endpoint separation wins. These are conservative heuristics. Outliers, stationary periods, pit routes, restarts or unusual layouts can still defeat them. No edge closes the endpoints. A failed window can be changed manually.

The shared projection tries rotations in three-degree steps to maximize uniform scale within the measured viewport. Source orientation disables rotation. Stroke widths are schematic. Drag or focus the map and use arrows to pan, +/− to zoom and 0 to reset. Mark a sample and move the slider or select another point to measure the absolute timestamp difference within one pass. The dashed comparison uses a second driver in the same session window. Passes can start in different places. Provider precision cannot establish lateral racing-line differences, track width or driving technique.

## Data still needed

- Verified layout IDs and validity dates, surveyed centerlines or boundaries with coordinate transforms and permitted redistribution. Corner numbering, sector crossings and start/finish require authoritative anchors in that frame.
- Driver-specific lap start timestamps in UTC for car samples, shared session/driver and lap identities, timing offsets, sampling tolerances and gap checks validated against independent timing landmarks. Packed car samples retain elapsed seconds and duration. Matching durations alone cannot confirm alignment. Speed, brake and throttle overlays remain disabled.
- More event recordings and independent control points before cross-season geometry or precise racing-line claims. Public use also requires approved rights and packaging.

## Local checks

Frontend Node suite 85/85, oxlint and Vite build passed. Circuit route JS 14.61 kB (5.66 kB gzip), review dist approximately 71 MiB including the existing snapshot. Chromium screenshots inspected at 1440 × 940 dark and 390 × 844 light with reduced motion. Tested zoom, keyboard pan/reset, comparison, interval selection, seven opening windows and 2025 Abu Dhabi archive fallback. Opening windows yielded 13–22 eligible traces per race. This is a point-in-time sample during possible acquisition. No Safari, Firefox, full accessibility or performance certification.
