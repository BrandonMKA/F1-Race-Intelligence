# Phase 10.3 — Storage planning

Run `python -m pipeline.v2.storage_plan --start 2023 --end 2026 --budget-mb 250`
after acquisition finishes and the base production review build passes the release
inventory. Redirect stdout to a local report if desired. Progress goes to stderr.
This is read-only: it invokes static delivery previews, never stages or publishes.
It validates each available race independently and then validates the chosen set.
Repeated base-build hashing and archive decompression can take time.

Selection is deterministic, whole-race, newest-first unless `--prefer EVENT` is
provided (repeatable). A budget is strict, measured in decimal MB, and includes
base assets, generated availability records and shared indexes. The greedy policy
is not a maximum-coverage optimizer. An accepted race can still have partial
provider coverage. Missing and invalid races are reported separately.

The planner does not change encoding. Existing gzip column data is already
compressed; further reductions require measured evidence and decoder qualification.
The report reflects a point-in-time scan; do not treat it as final if downloads
are in progress. No local archives are deleted. Publication still requires rights,
security, cost, browser and owner approval. Use static_delivery with explicit
selected events for a private loopback review only.
