# E.5 — Local weekly cycle integration

This is a local rehearsal, not an enabled hosted workflow. It connects the E.1–E.4 recovery and detail tools. It restores a pinned transport archive, copies the checkpoint, refreshes the disposable warehouse, seals the candidate, runs isolated detail acquisition and rolling-window qualification, then exports and verifies a new recovery archive. A skipped schedule does not generate a new asset. Failure leaves the previous archive untouched and records a blocked report. Neither the active pointer nor any hosted resource is changed.

## Prerequisites

- E.1–E.4 installed; current application build qualified separately.
- A verified previous recovery ZIP, its independently retained SHA-256 and bundle ID.
- No other acquisition or refresh process running; sufficient disk space for multiple copies and existing acquisition budgets. The local advisory lock coordinates this tool only.
- `.review/` exists. Output must be a fresh directory within `.review/`.
- Provider access and use must be permitted. No upload is performed.

## Usage

```sh
python -m pipeline.v2.weekly_cycle --help
```

Supply `--asset`, `--asset-sha256`, `--bundle-id`, `--app frontend/dist`, `--output .review/weekly-cycle-001`, and optionally `--trigger manual`. Without `--apply` the command only previews intent (it does not validate inputs). To run, add `--apply --acquisition-idle`. Run only after targeted recovery and a complete baseline bundle have been qualified. The resulting `cycle-report.json` is the decision record; use `next.zip` only when the report says `qualified-local-candidate`. This does not authorize redistribution. The tool intentionally retains temporary candidate files for diagnosis and does not prune prior detail or old archives.

## Remaining release requirements

The cycle validates the existing candidate staging preview; it does not materialize or deploy a Pages website, approve/promote a generation, or update a remote release pointer. A current build and actual DuckDB/provider integration rehearsal remain necessary. Existing-race corrections and missing recordings still block qualification when they cause incomplete delivery. The existing hosted weekly workflow remains unchanged. Durable hosted state, automated pointer advancement, rights to every uploaded file, retention bounds across generations, and production deployment authorization are outstanding. Do not enable hosted execution or upload the local asset until these are resolved.

Five orchestration fixture tests exercise success, skipped refresh, incomplete refresh, missing detail and concurrent execution. They mock the constituent operations; they do not establish end-to-end live qualification.
