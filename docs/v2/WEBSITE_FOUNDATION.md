# WP 3.1 — Static website foundation

Local review only. Browser reads manifest, event index and per-race JSON partitions without live API or database. Compatibility adapter derives existing dashboard fields; full legacy parity not claimed. Missing measurements remain unknown. Source rights remain production gates.

## Local preview
Run `python -m pipeline.v2.publish build`, then `python -m pipeline.v2.prepare_frontend` from root. Stop Vite before staging. Verified data is copied to ignored `frontend/public/data/`. Run `cd frontend && npm ci && npm run dev`. Never publish dist until a rights-approved release process exists. Reload after refreshing data.

## Design and qualification
Relative Vite base, HashRouter, lazy routes, original graphite theme, reduced-motion CSS, focus indicators and coverage notes. Existing JSX remains; TypeScript migration deferred. Run `node --test tests/snapshotAdapter.test.mjs`, `npm run lint`, `npm run build` in frontend and Python tests/lint at root. Review mobile, theme, deep-link reload, race charts and results-only coverage; record bundle sizes. No phase commit until WP 3.2 and review.
