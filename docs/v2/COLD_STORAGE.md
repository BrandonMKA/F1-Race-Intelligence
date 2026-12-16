# Local cold storage

The approved private two-season candidate is a prerequisite. The offline
compactor preserves all snapshot identities and validates exact restoration.
It keeps active and staged generations hot and archives only inactive canonical
snapshots, the reviewed corrected snapshot (with its hot acquisition copy
retained), and explicitly named superseded review builds. The review pool stores
identical SHA-256 payloads once. No active telemetry, warehouse, deployment
state, race rollback journal, or expiry gate is modified.

Preview: `python -m pipeline.v2.cold_storage`. Apply with the exact approval
from that preview and `--offline-confirmed` after stopping readers and writers.
Restore a cold snapshot with `--restore-snapshot SNAPSHOT_ID --offline-confirmed`.
Restore old review builds with `--restore-reviews ARCHIVE_ID --offline-confirmed`.
The archive ID is the filename stem of the review archive in `.review/cold-storage`.
Restore old review directories before serving or using their direct filesystem
paths. Existing snapshot verification automatically reads cold snapshots through
an isolated temporary directory. Other tools that need direct files must restore
first. The current publication and two-season candidate builders materialize
cold snapshot inputs. Independent off-device backup is not provided.

Interrupted `.cold-transaction-*` and `.review-transaction-*` directories are
retained. Do not delete them: inspect the transaction, source, and archive first.
Temporary space for a full restoration is required. Permanent historical expiry
and production activation still require their existing independent gates.
