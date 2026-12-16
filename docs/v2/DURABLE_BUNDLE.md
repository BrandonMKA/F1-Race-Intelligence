# Package E — portable local recovery inputs

The weekly workflow currently restores expiring state artifacts and requires a pinned
manually supplied detail artifact. This tool makes a local portable backup of both
inputs, independent of artifact expiry. It is not a hosted storage solution or a
publication authorization mechanism. Do not upload the bundle or commit it.

Use only while acquisition and refresh writers are idle. Select an already reviewed,
sealed state and the exact reviewed detail directory. Keep the independently reviewed
bundle ID outside the bundle (for example in an offline backup record). Use a private
backup destination outside the repository with sufficient free space. A second copy
on the same disk does not protect against disk failure. The detail limit is 2 GB;
state uses the existing 100 MB cap. Copying creates extra storage consumption.

Commands (replace all placeholders with real local paths and reviewed hashes):

```sh
python -m pipeline.v2.durable_bundle inspect --state STATE --detail DETAIL --detail-sha256 HASH
python -m pipeline.v2.durable_bundle export --state STATE --detail DETAIL --detail-sha256 HASH --output NEW_BACKUP
python -m pipeline.v2.durable_bundle verify --bundle NEW_BACKUP --bundle-id ID
python -m pipeline.v2.durable_bundle restore --bundle NEW_BACKUP --bundle-id ID --output NEW_RESTORE
```

The recovered state and detail subdirectories are inputs to existing recovery and
qualification tooling. They do not contain snapshots, which must be reconstructed
from the warehouse and checked against the sealed snapshot identity. This transport
check is not a substitute for full `weekly_candidate.qualify` on a rebuilt candidate.
It copies exactly the three checkpoint files and the pinned detail inventory; it
cannot establish data rights, completeness, or authenticity of a user-supplied pin.
No network, deletion of source data, hosted configuration or workflow changes occur.

Remaining: actual sealed-state transport drill, durable approved hosted storage,
automatic fresh detail acquisition, complete clean-runner recovery and owner approval.
