# Local development (WP 1.1 candidate)

No deployment or hosted database is required for the default test suite.
Use Python 3.13 and Node 22, matching the existing CI configuration.
From the repository root on macOS/Linux:

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -m "not legacy_db"
cd frontend
npm ci
npm run build
```

The existing fully pinned Python requirements are retained for now; install
availability must be verified locally. The legacy dashboard still needs its
API for actual race data until the static provider is implemented.
The default tests skip live PostgreSQL tests even if a URL is present.
To explicitly test the legacy database, set DATABASE_URL privately in .env
and run `python -m pytest --legacy-db -m legacy_db`. Never commit credentials.
Raw data, local databases and generated snapshots stay outside git.

WP 1.1 candidate: offline test selection, deterministic validation fixtures,
required-column and numeric validation, local setup documentation. Full local
installation, lint, build and test qualification still required. DuckDB schema,
source extraction configuration and migration belong to WP 1.2/2.1.
