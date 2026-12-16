# Phase 10.5 — Experience qualification

R08, R09 and R16: one main landmark, keyboard skip link, automated axe-core WCAG-tagged checks, responsive overflow, reduced-motion preference, and synthetic cold-load measurements.

Run from frontend with the private static review served on 127.0.0.1:4174:

```sh
node scripts/experience-qualification.mjs / 2026-12-race
```

The script scans eleven route/workspace states at desktop dark and mobile light with reduced motion enabled. It checks the default rendered workspace, not all interactive states. It blocks external requests and records violations and incomplete checks. All automated violations fail the run; incomplete findings need manual review. The single shared main landmark includes loading and error states; page containers retain their CSS classes.

Three fresh Chromium contexts measure homepage LCP at 375×812, 150 ms latency, 200,000 bytes/s download, 93,750 bytes/s upload, 4× CPU slowdown, cache disabled. Observed responses up to the measurement window are gzip-compressed locally to estimate compressed payload. This is not actual HTTP transfer size; Python's static server may deliver uncompressed responses. Every run must meet 2,000,000 estimated compressed bytes and 2,500 ms LCP. No measurement is a field Core Web Vitals result. Missing evidence fails. Reports are written to frontend/.review/experience-qualification (ignored).

Manual review remains required: contrast in custom charts, visible focus, screen-reader announcements, keyboard-only workflows, interactive replay states, reduced-motion equivalents, and real Safari/iOS. Automated checks cannot establish WCAG conformance. Use a freshly rebuilt private review containing the selected race, only after active acquisition finishes. Do not publish it.

Evidence: four pure budget tests and JavaScript syntax checked in the implementation environment; actual browser measurements, axe scans, frontend lint and production build pending owner execution. No acquisition or staged data changed.
