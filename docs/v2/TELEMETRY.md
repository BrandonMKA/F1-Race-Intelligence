# Telemetry Laboratory

Local-only selected-lap OpenF1 acquisition. Prepare the normal snapshot first. Run `python -m pipeline.v2.telemetry --event 2026-12-race --driver CODE --lap 5` using an actual driver code. Files live in frontend/telemetry-local (ignored, outside Vite public); the UI only reads them in development mode. No remote browser API requests. Race digest guards against stale files. Local aggregate 65 MB ceiling. Time alignment is elapsed lap time, not distance; brake is raw provider signal, not pressure. No GPS, replay or bulk publication yet. Free endpoint availability and redistribution rights remain unverified. Do not deploy local files.

Session roster identity: fetch the complete session roster and require a unique matching driver number, normalized acronym and session key. Reject conflicts; never substitute another number.

### Discovery and bounded acquisition
Use repeated --driver and --lap flags (up to four drivers and sixteen traces), or --discover for complete-lap eligibility metadata. Discovery does not guarantee car samples. The UI reads local availability files and shows the intersection. Valid cached traces are reused unless --force is supplied. Expected provider and lap failures are reported per driver or lap, with nonzero status. No public distribution.

## WP 7.11 · Lap and sector engineering review

Open Race Center → Telemetry. Select one or two drivers and a lap. The summary uses archived lap rows even when detailed sample files are unavailable. Discover local laps checks the eligibility intersection. Manual lap restores numerical input. Load traces reads existing packed files with legacy JSON fallback. The UI does not acquire data. While historical acquisition may be active, leave all acquisition commands above unused.

### Evidence and clock contract

- Validate event ID, digest, driver code and number where available, requested lap, schema, session key, OpenF1 source, bounds and strictly increasing elapsed samples. Compared records must share a session key and have distinct driver numbers. The archive event index does not provide an independent OpenF1 session key. The browser relies on the ingestion roster and event reconciliation.
- Provider records use elapsed seconds relative to that driver's lap start. Archive times use integer milliseconds. A sector view requires one matching timed lap per selection, three positive integer splits summing exactly to that lap, and matching duration rounded to milliseconds for each loaded trace. Missing splits or disagreement disable sector controls. Full-lap traces keep their own clocks. If one file is unavailable, the archive table still covers both selections while the trace legend identifies the loaded driver.
- Select a sector to subtract each driver's cumulative preceding splits from their timestamps. Samples at boundaries belong to the following sector, except that the final sector includes the lap endpoint. No time stretching, interpolation at sector boundaries or invented endpoints. Archive deltas are B minus A. Equal elapsed times imply neither equal distance nor simultaneous observations. These windows are derived from timing splits. Their physical placement on a circuit is unverified.
- Existing car files omit the original UTC lap start and absolute sample timestamps. Coordinate windows have a separate clock. Before enabling spatial overlays, preserve reviewed absolute timing provenance for both streams, cross-check session and driver IDs and independently validate offsets, error tolerances and dropouts at known landmarks. Acquisition and file formats remain unchanged.

### Reading the graphics

The car instrument and channel labels use the nearest observation within 0.5 s, bounded by each trace duration. The performance view uses the selected range. Speed is km/h, throttle percent, brake the raw provider value, gear a discrete index and engine speed rpm. Plot lines break at missing channel samples or gaps over one second. Coverage measures elapsed time between nearby samples divided by the selected duration, independent of individual signal completeness.

Input bands hold the left sample until its next neighbor within one second. Brake above zero takes priority. Otherwise throttle at least 95% is full, zero is coast and intermediate values are partial. Missing required inputs leave blanks. Next brake cycles through observed runs. The register flags partial intervals unless adjacent zero brake signals bound both edges. The first and minimum speeds exclude the release sample. Duration is an estimate from retained timestamps. A run can start or end inside a sector boundary or dropout. No claim of exact pedal onset, brake force, stopping distance or corner identity.

Read-only qualification used local lap-five files and synthetic tests of identity, clocks, missing channels, gaps, braking boundaries and independent sector offsets. Coverage is a point-in-time sample, not a historical completeness claim. No provider calls, public data changes or new dependencies.
