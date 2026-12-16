# Consolidated local storage retention

The cold-storage planner additionally recognizes the two explicitly retained review
roots `.review/cutover` and `.review/final-20261215T212403161291Z`.
These are not deleted permanently: the independent deduplicated ZIP retains every
file, directory, mode and checksum, and is verified by extraction before the
original copies are removed. Do not run old cutover tools against an archived
path until restoring that root. The two-season builder materializes the old
qualification build automatically in a temporary directory.

Run `python -m pipeline.v2.cold_storage` for a plan. Add `--apfs-clones` to
preview optional physical deduplication of identical D.9 rollback measurements.
Use the exact approval returned by that same plan with `--apply APPROVAL
--offline-confirmed` (and `--apfs-clones` if selected). Stop all readers/writers.
Copy-on-write clones retain separate inodes and all checked measurement bytes;
no hardlinks are used. Extended metadata/ACLs are skipped, birth time is not a
measurement property, and disk-free changes are observational only. APFS clones
do not reduce logical file-size totals and are not independent off-device backups.
Rollback originals remain at their existing paths. An unsupported clone operation
stops clone processing and retains original data. Existing compacted race
archives continue to use the prior restore procedure.

Restore either review root independently with `python -m pipeline.v2.cold_storage
--restore-review NAME --offline-confirmed`. The ZIP is retained. Existing
`--restore-reviews ARCHIVE_ID` and `--restore-snapshot SNAPSHOT_ID` still work.

The current candidate and all three analytical snapshots remain protected.
No corrected-generation activation, permanent historical measurement expiry,
production authorization or deployment is performed. The 2023–2024 expiry gate
still requires an activated corrected generation, matching successful refresh,
compatible qualified delivery, and rollback dependency qualification. Never
bypass that gate to meet a storage number.
