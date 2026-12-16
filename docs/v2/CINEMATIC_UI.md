# WP 3.2 — Cinematic dashboard and season explorer

Actual UI direction: fixed graphite navigation rail, original racing-inspired SVG artwork, editorial headline, compact metric tiles, responsive archive tables and restrained CSS motion. No external assets, paid services or video. Artwork is decorative, not a measured circuit or telemetry. Light and dark themes remain supported; reduced-motion users receive static content. Mobile navigation becomes a horizontal rail.

Overview reads the event index and latest archived race summary. Season explorer loads race summaries sequentially, not lap partitions, and calculates archived race points by driver and race-specific constructor. It does not claim official standings: sprint points, missing sessions and adjustments are excluded. Driver code is only a within-season identifier, not a globally stable career ID. Driver comparison is limited to two selections. Full career profiles, upcoming schedule, official standings, and richer circuit/replay animations remain pending future data and UI work. No fake upcoming dates or metrics.

Qualification: node unit tests, npm lint/build, browser review at desktop and mobile widths in both themes, reduced-motion review, latest race link and race navigation, comparison and archive search. Data remains local pending redistribution authorization. Commit only after Phase 3 review. TypeScript migration remains deferred.

## WP 7.10 · Website visual and analysis pass

The overview now uses a locally served, AI-generated concept car image (`frontend/public/art/garage.jpg`, about 396 KiB). The car is decorative and has no relationship to the featured winner or a particular team. The original SVG remains available. No remote fonts, scripts, image services or runtime dependencies were added.

- The latest archived round supplies the podium and fastest recorded lap. Each season bar links to its archive and counts sessions with positive lap row counts. This does not establish telemetry or full lap coverage.
- The season table orders drivers by the existing archived race-point totals. Use round buttons for winners and race links, or expand the top five to the full field. Positions use the archived classification, including any classified retirements. A dash indicates no positive position or a missing row. Driver codes remain within-season keys.
- Grid to finish draws a curve between two ranks. Net change equals grid position minus classification position. The curve has no time axis. Missing or nonpositive endpoints are excluded. Choose a driver with the menu for an unambiguous selection where curves cross. Team colors are presentation aids.
- Tire usage counts archived rows for any selected driver. Historical compounds retain separate labels. Unrecognized and missing values count as unknown. Profile links use the existing normalized names and inherit archive identity limitations.
- The motion treatment uses an initial camera move on the still image, scroll-linked bars where supported, and a short trace on driver selection. Reduced motion disables decorative animations while preserving the transforms that position timing tower rows. Mobile navigation keeps the active destination in view.

Local checks cover Chromium desktop dark and mobile light with reduced motion, navigation, archive search, round selection, field expansion, driver selection, tire selection and replay row placement. Safari, Firefox, screen reader testing and device performance measurements remain open. Local fixtures and generated snapshots stay outside Git. Public distribution still requires the existing release review.
