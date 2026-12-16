# Local storage closeout

This is an offline-only, explicitly approved migration of seven allowlisted inactive artifacts to a self-contained deduplicated cold ZIP. It does not retire active measurements, the qualified website, the portable weekly seed, canonical analytical snapshots, or the live warehouse. It does not activate hosted workflows or perform season expiry.

Run from repository root with the qualified local activation, previous cold snapshots and verified weekly seed in place. Stop all application, acquisition and maintenance writers before the archive or restore operation.

```sh
python -m pipeline.v2.local_closeout plan > /tmp/f1-local-closeout.json
python -m pipeline.v2.local_closeout archive --approval <approval_id> --offline-confirmed
python -m pipeline.v2.local_closeout status
```

Review all paths and blocked entries in the plan. `archive` recomputes the fingerprint, verifies the local qualification and seed, builds a self-contained archive using the existing cold-storage format, extracts and checks every file, and rechecks protected state before and after moving the redundant originals. It removes extracted copies only after those checks. No savings means no removal. File content and ordinary POSIX mode bits are preserved; timestamps, extended attributes and ACLs are not encoded by the existing cold archive format. Do not archive files whose additional metadata must be preserved. Do not run during concurrent writes.

The historical recovery and reactivation utilities still expect the old paths. Restore the complete archive first if any of those utilities are needed:

```sh
python -m pipeline.v2.local_closeout restore --approval <approval_id> --offline-confirmed
```

The restore refuses to replace any conflicting path and retains the archive. Record the receipt under `.review/closeout-storage/<approval_id>/receipt.json`. If interrupted with a `held` or `.transaction-*` directory, do not rerun archive or manually remove it: inspect the receipt and restore the verified archive first. This store is not an independent off-machine backup. The reported logical savings are not guaranteed APFS physical savings. The 950 MB target is advisory and this migration does not enforce it by deleting protected assets.
