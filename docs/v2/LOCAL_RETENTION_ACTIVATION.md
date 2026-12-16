# Local retention activation

The qualified 2025–2026 candidate is a projection of corrected full-history analytics,
not the active canonical full-history snapshot. The expiry gate previously required
three chronological canonical generations and identical full and delivery IDs.

The reviewed candidate is explicitly pinned. Preview with
`python -m pipeline.v2.expired_retention activate-plan`. Apply only the exact
approval with `activate --approval ID --offline-confirmed`. This operation verifies
both DuckDB snapshots, the cold predecessors, the restored prior review, the
independent research model, all 47 active race archives, and the exact compact
candidate. It retains a checksum-verified local state archive before swapping the
warehouse, staged analytics, research model, operations state, and local latest
pointer. It records `local-qualified`, not a successful provider refresh. The
production generation pointer, publication flags, workflows and provider settings
are untouched. This is not an off-device or hosted rollback qualification.

The previous local state is retained at `.review/local-retention-activation`.
`restore-activation --approval ID --offline-confirmed` restores the analytical
state only when the current files still match the transaction; it does not undo
race-level recovery. Interrupted transactions retain evidence. Do not delete that
journal or archive. If an interruption happened before record.json was written,
inspect it first; no canonical state is swapped before the record is durable.

After activation, use the existing `plan` and `quarantine` commands for the pinned
review. Check the protected seasons and candidate inventory. Quarantine is
reversible; only an explicitly approved `purge` permanently expires historical
measurement directories. Every verified predecessor's active window remains
protected. The exact documented Monaco omission is accepted only for this local
retention qualification; production checks remain unchanged.

No original data, pointer, workflow, deployment or expiry is changed by the source
installer. Live qualification, actual savings and hosted recovery remain pending.
