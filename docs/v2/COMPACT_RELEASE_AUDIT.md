# Package G.3 — compact candidate integrity review

The original base-build audit remains unchanged for existing callers, including the
Pages gate. The new opt-in compact review validates the staged tree using an
independently retained exact staging candidate ID and the complete stage inventory.
It does not authorize publication, change the source snapshot or weaken the existing
release gates. It cannot make a private review into a production deployment.

## Use after recovery and while acquisition is idle

Choose a verified predecessor from `local-data/snapshots` and use a fresh review name.
Generate the complete public-profile preview with `static_delivery --profile public
--previous-snapshot <verified-id> --budget-mb 500 --inventory`. Retain the output
outside the candidate tree and independently record the candidate ID. Review the
missing feature and roster gap fields; do not stage a candidate with missing
features. Only after approving this **private staging** candidate, repeat the same
command with `--apply --approved-candidate <retained-id>` and a fresh `--name`.
Keep the full applied report. Both CLI reports may end with the known private-review
notice; the reader handles that exact suffix. Then run:

```sh
python -m pipeline.v2.release_audit --build .review/<name> \
  --delivery-report .review/<applied-report>.json \
  --candidate-id <independently-retained-id> --report-only
```

The report-only exit code is zero for a matching compact candidate, nonzero on an
integrity failure. Without report-only the release command still exits nonzero
because release authorization is not established. The standalone compact audit
command returns zero on transport integrity success only.

## Validation scope

The audit checks full tree inventory, byte budget, original manifest identity,
reconstructed original base fingerprint, every generated file hash and size,
streamed decompressed historical lap hashes, two-season scope, matching indexes,
trace/availability file counts, circuit manifest presence, relative entry assets,
optional model identity and a final tree hash. Older analytical partitions must
remain present; older detail paths cannot enter the generated inventory.

The pinned report is not a signature or independent proof of provider rights.
This audit relies on the existing stager's semantic validation of the source
measurements and baseline history; it does not re-run telemetry channel or circuit
geometry validation or attest numerical equivalence to original measurements.
Run the original staging and archive qualification first. Roster/window gaps remain
visible and are not treated as complete driver coverage. It does not approve
publication, verify hosted costs, perform browser qualification, upload assets or
modify the existing Pages gate. Run against a quiescent build, not active writers.

## Tests

Synthetic compact fixtures and existing base-audit tests run without DuckDB. An
additional real-stager fixture test requires the repository dependencies, including
DuckDB. Full local formatting, archive, actual candidate and browser tests remain
required. No data cleanup or acquisition is part of this package.
