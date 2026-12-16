# Package E.3 — Local recovery-generation pointer

This tool selects an already retained, locally qualified generation created by
`weekly_candidate --approve`. It never creates a qualified generation, uploads
an asset, modifies an acquisition file, or authorizes publication. E.2's release
transport remains a separate read-only hosted rehearsal.

Run from the repository root with the project's virtual environment activated.

```bash
python -m pipeline.v2.generation_pointer status
```

The initial revision is 0 with no active generation. If a retained generation
exists, use its actual approval ID (directory name, 64 lowercase hex digits).
Review its qualification report before selecting it. Replace KEY and REVISION
below with the chosen ID and revision returned by status.

```bash
python -m pipeline.v2.generation_pointer promote --key KEY --expected-revision REVISION
python -m pipeline.v2.generation_pointer promote --key KEY --expected-revision REVISION --apply
```

Without `--apply`, the operation is a preview. Applied operations acquire a
nonblocking local advisory lock and atomically replace a small pointer file
under `weekly-state/`. Stale revision numbers, invalid approvals, changed state
files, older refreshes, historical regression and loss of still-eligible detail
counts are rejected. Previous generations are never pruned. A successful
promotion does not imply complete observation coverage or redistribution rights.

Explicit rollback uses the same revision check and can only select a previously
active generation that still validates. A rollback does not delete subsequent
retained generations. Use a new destination to restore a disposable copy:

```bash
python -m pipeline.v2.generation_pointer rollback --key KEY --expected-revision REVISION
python -m pipeline.v2.generation_pointer rollback --key KEY --expected-revision REVISION --apply
python -m pipeline.v2.generation_pointer restore --destination weekly-state/recovered --apply
```

Do not run retention, acquisition, refresh or recovery writers concurrently.
The pointer lock coordinates this tool's own operations, not other processes.
A local pointer is not signed or a remote transactional compare-and-swap. The
existing weekly workflow does not consume it automatically. Durable remote
pointer storage, authorized remote promotion, automatic detail acquisition,
actual recovery rehearsal and hosted qualification remain open. No publication
or cleanup is authorized by this tool. The fixture tests exercise pointer
transactions; the synthetic DuckDB checkpoint test requires DuckDB.
