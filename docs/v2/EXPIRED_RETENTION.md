# C.2 — Expired measurement retention

The existing retention inventory remains read-only. `pipeline.v2.expired_retention`
is an explicit extension for whole historical race directories only. It excludes
unknown races, active seasons, and the advanced windows of all verified snapshot
predecessors. It verifies the current successful refresh, matching model,
independent model reconstruction from analytical partitions, and complete compact
public-profile review using existing validators. No data rights or publication
approval is inferred. Full local and hosted qualification remains outstanding.

Plan with the actual compact review directory and its pinned stage report:

```sh
.venv/bin/python -m pipeline.v2.expired_retention plan \
  --site .review/ACTUAL_REVIEW/site --report .review/ACTUAL_REVIEW/delivery.json \
  > .review/c2-expiry-plan.json
```

The plan contains the exact directories, file paths, hashes, logical bytes and
approval ID. Review every entry, custom research dependencies and recovery
requirements before explicitly authorizing quarantine. Stop all writers first.
The acquisition lock covers cooperating processes only. Quarantine moves files
within the repository and does not reclaim disk space. Use `restore` with the
same approval ID to undo quarantine, including an interrupted move. `purge`
requires a separate owner decision and rechecks the manifest, current window,
compact review and fingerprints. Purge is irreversible; ensure independent
backups if needed. An interrupted purge may be partial; stop and review the
manifest and remaining files rather than attempting to rerun blindly.

The plan does not include the cache, legacy fallback, review builds, warehouse,
analytics or snapshots. The allowed measurement filenames are deliberately
narrow. Any unexpected file blocks the entire plan. Older snapshots can delay
cleanup if they still need the outgoing season; this is intentional until
independent rollback-detail transport is qualified. No automatic purge or
hosted workflow activation is implemented. Fixture tests require DuckDB to
import the existing retention code; run them in the project virtualenv.
