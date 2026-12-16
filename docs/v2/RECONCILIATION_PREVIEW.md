# Session reconciliation preview (D.2)

Run after the D.1 live metadata preflight:

```sh
python -m pipeline.v2.reconciliation_preview --evidence .review/session-evidence.json
```

This read-only command checks the report against the current verified snapshot,
including its ID, per-race digest, start time, unique candidate, classification,
complete provider roster, and session-specific correction list. It emits only
consistent previews or blocked events. It never authorizes acquisition, updates
warehouse identities, edits recordings, or changes release gates.

The evidence report contains fingerprints of upstream payloads but not the full
payloads. The preview is therefore a consistency check, not an independent
verification of provenance or a tamper-proof approval record. Review the live
report before integrating reconciled identities into writers and validators.

Eight new fixture tests and ten D.1 tests passed in the exported source
environment. Black/Ruff and real local snapshot qualification remain pending.
No historical measurements were recovered. Next: review live evidence, then
implement and qualify session-aware acquisition and delivery together.

## Reviewed legacy entries, 2026-12-15

The default command remains read-only. Review the source evidence first. For an isolated candidate, add `--copy-name NAME` and repeat `--reviewed-sha256 HASH` for the specific preview fingerprints. The command checks live evidence against the staged snapshot, then checks the selected rows against the corresponding warehouse races under their original digests. A successful run creates a new `.review/NAME.duckdb`. Never substitute the copy for a production checkpoint without requalification.

Each selected session stores its reviewed classification and session roster in local source detail. Snapshot export revalidates the evidence and resolves the race numbers in that race's results. It publishes the provider session key and evidence fingerprint. The source digest stays fixed for recording reuse. The summary and snapshot hashes change. The shared driver dimension and original race rows stay intact. Fresh legacy imports leave unknown entry numbers empty. Provider classifications and FastF1 race results supply race-specific numbers directly.

The acquisition resolver reads the exported results and still requires one matching code and number in the provider session. Archive audit, delivery, telemetry and full replay check the race entry. A wrong session, stale digest, missing number or different driver blocks association. Unresolved events need separate evidence. A reviewed copy alone does not recover recordings, rebuild snapshots or enable publication.
