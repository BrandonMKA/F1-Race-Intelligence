# F.3 — Final private application qualification

Run only with all acquisition and snapshot writers stopped. From the repository root, activate the existing virtual environment and execute:

```sh
V2_DIAGNOSTICS=1 python -m pipeline.v2.final_qualification --acquisition-idle --event 2026-12-race
```

The runner executes Python lint, formatting and offline tests, frontend tests and lint, a fresh Vite build in a unique ignored `.review/final-*` directory, technical audit, rights inventory and the existing isolated compact static browser and experience qualification. It leaves existing `frontend/dist` and historical inputs intact. It needs installed dependencies, a prepared analytical snapshot and valid selected-race recordings. The build is retained for private inspection, so account for its disk space before running. Review the per-command logs and summary JSON; browser diagnostics are stored in `frontend/.review`. The before/after fingerprint applies to the base build, not the transient selected-race staged site.

A report-only rights inventory is not legal clearance. The selected-race browser rehearsal is not full-window qualification. Manual contrast, label, screen reader, real-device and visual review remain necessary; final public candidate coverage, rights, hosted recovery, costs and owner authorization remain separate gates. No release or deletion is performed. Do not create promotional media before publication.

Evidence from exported source: three new summary tests and three existing closeout tests passed; 123 frontend unit tests passed after applying prior installers to a private copy. Full local lint, format, build and browser qualification not executed in the source-only environment.
