# Package E.4 — Isolated new-race measurement acquisition

This is a local, opt-in orchestration layer over the existing bulk acquisition
engine. It does not change the warehouse, the original archive, the weekly
workflow, or publication permissions. It is not an unattended hosted solution.

## Inputs and prerequisites

- Previous and incoming sealed weekly state directories, produced using the
  existing weekly gate and refresh workflow. The incoming directory must
  contain its verified snapshot. The previous checkpoint supplies the baseline.
- Retained packed input directory and its independently retained SHA-256
  fingerprint (from `deployment_plan.fingerprint`, not an untrusted new hash).
- Current base Vite build (`frontend/dist`, or an isolated equivalent).
- Existing `.review` directory with at least 18 GB free for the conservative
  isolated acquisition budgets, and a new output name below `.review`.

Example: replace PREVIOUS, INCOMING, PACKED and HASH with actual verified
paths and a previously recorded fingerprint. From the repository root:

```bash
python -m pipeline.v2.weekly_detail \
  --previous PREVIOUS --state INCOMING --packed PACKED \
  --detail-sha256 HASH --app frontend/dist --output .review/weekly-detail-001
```

This preview validates the checkpoints and input fingerprint, rejects history
regressions, and identifies newly added eligible completed races. It writes
nothing and makes no network requests. An unchanged week selects no races.
Historical backfills, existing-race corrections and partially recorded new
races are intentionally not repaired by this command.

To execute only after reviewing inputs, stop other provider acquisition and
refresh processes, allow at least 60 seconds after prior provider requests,
then repeat with `--apply --acquisition-idle`. The tool uses a separate copy of
packed detail and the snapshot and invokes the bulk engine for at most one new
race by default (up to three with `--max-new-races`). Each race must pass the
existing complete archive audit; total acquisition time is bounded to one hour,
with a 60-second cooldown between subprocesses. The bulk engine retains its
provider pacing and original file formats. Original inputs are not overwritten.
The advisory lock coordinates this tool only; other writers must remain idle.

A final `weekly_candidate.qualify` rebuilds and previews the rolling window
from the sealed candidate and staged detail. Any missing feature blocks local
qualification. The candidate includes a fingerprint of the staged packed tree.
A failed or interrupted attempt leaves its partial downloads in the isolated
output for inspection, but never promotes or publishes them. Use a new output
name for a subsequent attempt; do not automatically redownload a failed run.
Existing archived gaps and corrected race digests still require targeted recovery.

The JSON report is `weekly-detail-report.json` inside the output. A successful
report is local qualification only; rights, cost, production qualification,
remote durable storage, automatic hosted promotion and activation remain open.
The existing GitHub Actions workflow is unchanged. No datasets are uploaded.

## Evidence

Eight offline tests exercise selection, rollover, historical regression, new-race
bounds, isolated subprocess arguments, no-write preview and candidate failure
isolation. The orchestration tests use fixture validation and acquisition
functions, not live provider responses. Full DuckDB and hosted qualification
remain pending.
