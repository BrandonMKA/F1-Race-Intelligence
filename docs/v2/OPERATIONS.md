# Weekly candidate operations

The workflow in `.github/workflows/v2-weekly.yml` targets Monday at 06:00 America/New_York. Two UTC slots cover daylight and standard time. The Python runner filters the slot using the Eastern offset. Tuesday retries only if no successful current-year refresh was recorded for the week. Manual dispatch bypasses the weekly skip and accepts an optional year. Scheduled execution can be delayed. A run crossing into another day can require manual recovery.

## Activation gates

Hosted execution remains unqualified. Only the default branch is eligible and all four boolean repository variables must be true for the candidate job.

- `V2_ARTIFACT_DATA_APPROVED` requires source redistribution, attribution and artifact contents review.
- `V2_RUNNER_BUDGET_APPROVED` requires verification of runner eligibility, aggregate retention, no-charge limits and billing settings.
- `V2_ROLLBACK_TESTED` requires an approved recovery rehearsal and a durable prior copy.

- `V2_DURABLE_RESTORE_TESTED` requires a successful recovery independent of Actions expiry.

Two more inputs identify an already approved same-repository artifact named `v2-approved-detail`. Set neither until its exact data and transfer are cleared. `V2_DETAIL_RUN_ID` identifies the trusted run. `V2_DETAIL_SHA256` is the first value returned by `pipeline.v2.deployment_plan.fingerprint` for the extracted directory with event folders at its root. The workflow does not create this artifact. Missing, expired, changed or oversized inputs prevent checkpoint upload. Refresh the approved input as new races arrive. No independent hosted source of long-lived state is connected.

Keep these gates closed until owner approval. Review action versions and the independent legacy schedule before cutover. Leave the legacy workflow unchanged during acquisition. Do not run local refresh commands against the active warehouse.

## Candidate flow

1. The isolated runner tests offline and examines the last 30 successful default-branch workflow runs for retained state. It downloads the most recent nonexpired approved artifact into `weekly-state`.
2. The restore gate requires the warehouse, operations status and checkpoint. It checks file hashes, successful status, snapshot identity and race count. This detects accidental changes. It does not authenticate a maliciously replaced artifact. Never trust unreviewed artifacts.
3. A missing state stops scheduled refresh. For first initialization only, an explicit manual bootstrap can start with an empty directory. Existing state takes precedence. Old artifacts without checkpoints require separate recovery and validation. Do not bootstrap over lost history.
4. Jolpica refresh revisits the two-round correction window. Incomplete provider coverage fails the job. A no-change run records the successful check separately from the last snapshot identity change. Changes in metadata can change identity.
5. A new candidate must verify all staged partitions and preserve each previous race's result, lap and timed-lap counts. A downward correction requires investigation. Review the previous artifact and provider records before accepting any corrected baseline.
6. The clean runner copies only the sealed preloads into a new build input directory, tests and builds the frontend, reproduces the snapshot from the checkpoint, rebuilds the research model and previews the compact window. Missing whole features stop retention. Review roster and observation gaps separately.
7. Successful candidates produce an Actions summary and retain only warehouse, status and checkpoint, capped together at 100 MB for 30 days. The snapshot itself stays on the ephemeral runner. The job never stages the website, deploys Pages or commits files.

## Recovery

After failure inspect logs and check the prior successful artifact. Restore the approved three files into an isolated directory and run `python -m pipeline.v2.weekly_gate restore --root PATH` before reusing them. Keep prior artifacts until a candidate has passed integrity and coverage checks. Expired or missing state needs a separately approved historical recovery. A single current season cannot restore that history.

Offline tests simulate successful and unchanged runs, DST selection, Tuesday recovery, incomplete ingestion, loss of coverage and altered state. Hosted artifact round trips and provider calls have not been executed. See [Phase 9](PHASE_9.md) for read-only checks.

## Local recovery and rollover

Work only when acquisition has stopped. Use a clean audited frontend build and a separately sealed candidate in ignored `weekly-state/incoming` with its snapshot. Run from the repository root.

```sh
.venv/bin/python -m pipeline.v2.weekly_candidate
.venv/bin/python -m pipeline.v2.weekly_candidate --approve EXACT_REVIEWED_APPROVAL_ID
```

The second command is conditional on review of the first report. It rechecks the candidate, then retains a new generation with its qualification record in `weekly-state/retained`. The local aggregate cap is 500 MB by design, independent of the 100 MB checkpoint limit and public build budget. It stops on capacity and never prunes. Keep the current and two earlier verified generations plus required backups.

For a restore drill, use `--restore APPROVAL_ID` with a vacant incoming path to recover the three checkpoint files. For a refresh use `--refresh-from APPROVAL_ID` instead, also with a vacant incoming path. This runs the combined adapter on a disposable copy. Pass the scheduled UTC cron string via `--trigger` for the Eastern slot filter. Default manual refresh can contact providers. A successful seal proposes a new window, excludes outgoing detail from the preview and keeps historical analysis. Failed qualification leaves the retained generation intact. Inspect any rejected incoming candidate before reusing the workspace. Neither command activates a site or triggers cleanup. Fixture drills passed. No actual approved local generation or hosted restore was created.
