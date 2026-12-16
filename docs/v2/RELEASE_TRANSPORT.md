# Package E.2 — durable release transport (disabled until approval)

GitHub Releases can carry a reviewed recovery ZIP without relying on Actions artifact
expiry. Each release asset must be under 2 GiB. Public repository release assets are
public downloads, so **never upload local research data or a bundle without explicit
source-specific redistribution and owner approval**. This is a transport option, not
permission to publish. GitHub documents release limits at
https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases.

The existing weekly workflow is unchanged: a pinned release is a recovery seed, not
necessarily the latest state. Automatically falling back to an older seed could
regress coverage. A future promotion mechanism must retain exact approved generations,
verify monotonic coverage, and safely advance a trusted pointer only after successful
qualification. Automatic acquisition of new eligible details remains unresolved.

## Offline transport

With all writers idle, use the E.1 utility to create a reviewed bundle outside the
repository. The following placeholders require actual paths and independently retained
IDs. Commands do not upload anything:

```sh
python -m pipeline.v2.release_transport pack --bundle BUNDLE --bundle-id ID --output NEW.zip
python -m pipeline.v2.release_transport restore --asset NEW.zip --asset-sha256 HASH --bundle-id ID --output NEW_RESTORE
```

The ZIP stores already compressed measurement files without recompressing. It verifies
both the asset hash and the E.1 bundle ID, rejects unsafe archive members, enforces
expanded size/member caps and restores into a new directory. Packing performs a full
roundtrip, so allow sufficient temporary disk space. Do not create a real archive
until the selected inputs and rights have been reviewed. The utility does not establish
provenance or publication authorization.

## Hosted rehearsal (not activated)

A manual-only workflow, `v2-release-restore.yml`, requires the existing artifact and
runner approvals plus `V2_RELEASE_RESTORE_APPROVED=true`. It consumes a separately
approved release `v2-recovery-<bundle ID>` containing `recovery.zip`. Set independently
reviewed `V2_RECOVERY_RELEASE_TAG`, `V2_RECOVERY_ASSET_SHA256` and
`V2_RECOVERY_BUNDLE_ID` only after explicit approval. Prefer synthetic data for the first
rehearsal. The workflow has read-only contents permission; it restores and reconstructs
the sealed snapshot on a clean runner. It does not upload, deploy, or advance weekly
state. Do not enable or dispatch it without owner approval.

## Remaining barriers

- Actual hosted rehearsal, eligibility and cost verification.
- Rights for every byte in a real recovery bundle (including warehouse and detail).
- Durable latest-generation promotion and rollback, with at least two valid predecessors.
- Automatic fresh detail acquisition without manual weekly input.
- Final candidate qualification and publication authorization.
- Scheduled public workflows can be disabled after 60 days without repository activity;
  scheduled execution may also be delayed. See
  https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows.

No permanent zero-cost uptime guarantee is possible. A local-only scheduler is an
alternative if data cannot be publicly hosted, but depends on an awake computer.
