# Package 3 — Recovery objects and guarded retirement

## Status and constraints

The owner's offline weekly rehearsal passed (328 tests; four lifecycle phases).
The 419,420,057-byte historical-expiry manifest was verified absent from both
original and quarantine paths. The existing seed is a 340,107,297-byte portable
ZIP. The 47-race website is 211,674,335 bytes. No data publication is authorized.

The recovery-object implementation stores byte-identical ZIP payload segments
and ZIP metadata as SHA-256-addressed compressed objects in a private SQLite
file. Members are split at local ZIP payload boundaries. Reconstructed archives
must match their original independent SHA-256; the existing release transport
validator remains authoritative for safe member extraction and bundle identity.
Manually imported archives are pinned. The original ZIP remains unchanged.

New persistent weekly generations retain only proof and transport metadata in
`retained/` and `assets/`; the three checkpoint files are recovered from the
same object store and checked against the qualification proof. Older raw
checkpoints and ZIPs continue to work. Promotion uses the existing generation
pointer. Full ZIP reconstruction is also required before explicit rollback to
a compact checkpoint. A single shared database is not independent backup
media: preserve a portable externally verified recovery asset outside the store.

## Qualification

```sh
python -m black pipeline/v2/recovery_objects.py pipeline/v2/generation_retention.py \
    pipeline/v2/weekly_cycle.py pipeline/v2/weekly_candidate.py \
    pipeline/v2/generation_pointer.py pipeline/v2/weekly_rehearsal.py \
    tests/test_recovery_objects.py
python -m ruff check . --fix
python -m pytest -m 'not legacy_db' -q
python -m pipeline.v2.weekly_rehearsal --apply --offline-confirmed \
    | tee /tmp/f1-object-rehearsal.json
```

The rehearsal imports the original seed into a **disposable** object store,
performs the failed Monday and successful Tuesday cycle, validates promotion,
reconstructs the new ZIP and verifies its existing transport identity, then
checks duplicate Tuesday execution. It reports original combined ZIP bytes,
compressed object bytes, actual SQLite file bytes and the difference; this is
not a claim of reclaimed physical disk space. It checks that pruning is blocked
with only one distinct weekly analytical snapshot. All rehearsal workspace data
are removed; existing recovery assets and measurements remain unchanged.

## Future persistent retention

`weekly_cycle --store weekly-state` uses the object store automatically for new
promotions. The ordinary pinned seed arguments are still required for the first
run. This remains a private/local provider operation, not a hosted activation.
The store must exist before execution. Do not run it alongside other acquisition
writers. Automatic retention planning and local budget reporting accompany a
successful promotion. Local preferred storage is 950 MB; an over-target reading
is reported rather than dropping a qualified refresh. The existing 500 MB
public delivery gate is unchanged. The local scan reports its exact scope.

A retention plan protects the active checkpoint, its newest two distinct
analytical predecessors, all legacy checkpoints, manually pinned imports and
unassociated manifests. No-op refreshes do not count as new analytical
snapshots. A rollback or an insufficient distinct-history count blocks pruning.
The plan records protected seasons and candidate archive-expiry seasons. The
weekly detail candidate still omits out-of-window recordings; the active source
archive is not deleted by this module.

```sh
python -m pipeline.v2.generation_retention plan --store weekly-state
```

The `prune` operation is irreversible retirement of eligible recovery archive
content; it requires `--approval <exact plan approval_id> --apply
--offline-confirmed`. Do not run it until the owner explicitly approves the
specific plan and an independent backup is available. It restores every
protected bundle through the original transport verifier, checks the exact
checkpoint identity, rechecks the manifest inventory and pointer, then performs
retirement and reachability-based object collection in one SQLite transaction.
Retired generation metadata and pointer history remain for audit; rollback to a
retired generation is rejected. SQLite free pages can be reused, but the file
size may not immediately shrink. No automatic VACUUM or source-data purge is
performed. The preexisting `expired_retention` tool remains authoritative for
permanent source-measurement deletion.

The inactive `v2-weekly-recovery-draft.yml` is a design draft for a read-only
pinned-release runner. It is outside `.github/workflows`, has no upload or
publication step, and does not replace the scheduled workflow. Durable hosted
pointer publication, actual provider access, cost/rights approvals, exact
production browser qualification, existing local archive migration and the
800–950 MB local storage target remain open. No old recovery assets are removed
by installation or the rehearsal.
