# Deployment closeout

Run `python -m pipeline.v2.deployment_closeout --apply --evidence .review/production-...`.
The command reads the exact local qualification evidence, independently audits the staged
candidate and checks the portable seed checksum. Optional `--inspect-remote` uses only
GitHub CLI GET requests. No files are written by this command.

The existing Pages workflow and pages_gate must not be bypassed. The current candidate
is private-review-only, lacks public-release authorization, and has the reviewed Monaco
replay omission. The existing production audit explicitly rejects these conditions.
A separate policy decision and a newly qualified production candidate are required;
never edit the report or manifest to manufacture authorization.

Before uploading any recovery archive, review redistribution rights for the entire
archive, including legacy history and detailed data. A prerelease in a public repo is
public. Keep the portable seed until remote restore is independently verified.
Review the inactive durable weekly draft, existing active workflow inventory and
actual account billing limits before enabling anything. Remote deletion is not
implemented by this package. Keep three distinct recoverable analytical generations.

Cutover order: rights and policy clearance; new production candidate and owner dossier
using existing pages_gate.CLEARANCES; verify hosted costs and provider access; separately
approve recovery bootstrap; verify remote restore; approve workflow replacement and
Pages artifact publication; smoke-test deployed hashes; verify rollback; inventory
legacy consumers; separately authorize retirement of Vercel, Render and Neon. Export
and independently restore Neon before any retirement. No destructive command is supplied.
