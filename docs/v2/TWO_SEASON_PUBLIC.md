# C.3 — Two-season public shell

The owner is considering a strict two-season public site while retaining local
historical training inputs. This private projection is a first implementation
of that boundary. It uses completed classified races to derive the window,
rebuilds the served event index and file manifest, physically omits excluded
race partitions, filters model reports to the same race IDs and records the
full-history training snapshot ID. It does not retrain the model or change the
source snapshot, warehouse, raw archives or recovery generations. The new
snapshot is not authorized for publication.

Run a preview against a clean, full-history Vite build with its matching model:

```sh
.venv/bin/python -m pipeline.v2.two_season \
  --build .review/final-20261215T212403161291Z/site \
  --output .review/two-season-shell
```

Use a new output directory. To stage, repeat with `--apply --approved ID`,
where ID is the candidate_id returned by the preview. Staging checks the full
analytical source and projected snapshot with the existing archive audit,
verifies exact bytes, and never overwrites an existing candidate. Stop build
and data writers during this operation. The output is an analytics shell,
not a compact advanced-detail release. Do not promote it as a warehouse
snapshot, use it as a full-history baseline, or deploy it. Existing weekly
and production compact audits assume all-history snapshots and must be
adapted explicitly before integration. Embedded frontend content and browser
navigation still need qualification, and model provenance must be independently
reconstructed from full local training data before release. No automatic
pruning or deletion is enabled. All-history local recovery requirements remain.
