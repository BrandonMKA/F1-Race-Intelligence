# Phase 10.1 — Release qualification inventory

The normal Vite build remains a private review build. Never deploy it simply because it builds successfully. This package adds an independent read-only audit; it neither changes snapshot authorization nor enables deployment or hosted jobs.

From the repository root, using the existing environment, after a local Vite build:

```sh
.venv/bin/python -m pipeline.v2.release_audit --report-only
.venv/bin/python -m pipeline.v2.release_audit
```

Both commands report the same JSON. The default command exits 1 (blocked); `--report-only` exits 0 for inspection, **not** release approval. Missing builds fail checks. The audit reads the built files only, not the live acquisition directories. It rejects unexpected paths and symlinks, checks the 500 MB cutoff and reports the 250/350 MB bands, checks relative HTML asset references, verifies snapshot SHA-256 and sizes, manifest identity, schema, race count and partition inventory. It does not prove semantic lap coverage, browser functionality, provenance or absence of embedded secrets. The allowlist describes the current private review output, not an approved publication list. Any future approved detail format requires explicit review and an updated gate.

## Open release gates

| Gate | Evidence needed | Requirements |
|---|---|---|
| Production detail delivery | Approved, checksummed detail inventory and browser tests against static production output (not Vite dev middleware) | R02, R04, R07, R10 |
| Source and asset rights | Source-specific permissions, attribution, allowed subset, owner review; review all generated model and visual assets too | R13 |
| Security | Secret scan of source and output, dependency and workflow review, pinned actions, restricted workflow permissions | R11 |
| Browsers and performance | Chrome, Safari, Firefox, mobile, project-path navigation, keyboard, motion and accessibility evidence, compressed route budget and measured LCP | R08, R09, R15, R16 |
| Cost and recovery | Owner billing review, remote state restore, tested rollback, hosted job evidence and no paid runtime dependencies | R01, R03, R04, R14 |
| Authorization | Owner explicitly approves the exact candidate and deployment | R04, R13 |

These gates are deliberately blocked in code until later packages implement evidence validation. Changing the manifest flag or using report-only cannot authorize release. The audit does not replace Phase 9 archive verification or buildBudget.mjs. No new dependency, network call or generated data write. Keep the acquisition running and its directories untouched. Next: design an independently validated, rights-gated static delivery path for detailed telemetry and coordinates, with explicit unavailable states and storage measurements.
