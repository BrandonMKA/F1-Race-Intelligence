# WP 1.2 — Legacy migration foundation

Review before committing; phase commits only. This is a local archival bridge, not the final canonical warehouse or public dataset. The six legacy tables retain IDs, nulls, decimal points, timestamps and constraints. PostgreSQL is accessed in a read-only repeatable-read transaction. Ordered row counts and SHA-256 digests must match before a new DuckDB file is installed. No existing destination is overwritten. This implementation reads one table into memory at a time; chunked migration is deferred if measurements warrant it.

## Verify offline
From repository root, activate the existing virtual environment, install `python -m pip install -r requirements-v2.txt`, then run `python -m pytest tests/test_legacy_migration.py -v` and the WP 1.1 offline suite. Synthetic rows only; no external service required.

## Optional real migration
With your existing local DATABASE_URL configured, run `python -m pipeline.migration --target local-data/legacy.duckdb`. Keep the database private and save the printed report locally. Do not commit it. If Neon is inaccessible, record the blocker; rebuild from permitted sources in phase 2. Do not claim migration parity for data that cannot be retrieved. Check table counts and sample analytics before approving phase completion. Source rights and public redistribution are separate gates.

## Status
Implementation prepared; local verification pending. WP 1.1 must also pass before phase 1 is committed. No production cutover, remote mutation, or deletion is performed.
