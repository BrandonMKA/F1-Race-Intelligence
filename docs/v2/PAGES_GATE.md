# G.2 — Manual Pages deployment gate

This is a disabled-by-default deployment skeleton, not a production-ready path.
The existing release audit always reports release_ready=false and rejects the
compact detail format. The new gate preserves this refusal. Do not change
flags or upload a candidate to work around it.

For local inspection of a frozen candidate directory, obtain its tree hash:

    python -c 'from pipeline.v2.deployment_plan import fingerprint; import sys; print(fingerprint(sys.argv[1])[0])' /path/to/site
    python -m pipeline.v2.pages_gate --build /path/to/site --expected REVIEWED_SHA256

A matching hash establishes byte identity, not permission. A blocked exit is
expected. No artifacts or remote settings are created by this command.

After source rights, complete compact delivery qualification, security,
manual accessibility, budget, hosted recovery and owner approval are resolved,
review the audit implementation separately and qualify a real release path.
The workflow accepts a same-repository run ID with an explicitly approved
artifact named `v2-approved-pages-candidate`. No producer is added here;
never upload a private review or original measurements. The reviewed tree hash
must match the dispatch input and the owner-controlled repository variable.
The verify job has read-only permissions; only the deploy job receives Pages
and OIDC write permissions. Configure the github-pages environment with default
branch restriction and available required reviewers before any activation.
Review and pin action dependencies to reviewed immutable commit SHAs before
activation. Keep V2_PAGES_ENABLED unset until explicitly authorized. Existing
runner, artifact and rollback approvals also remain required.

For rollback, retain the exact previously approved static distribution and
its evidence independently of expiring artifacts. Re-review rights, verify
its fingerprint, and use the same manual deployment path after approval.
No automatic rollback or artifact publishing is implemented. Do not restore
warehouse state merely to roll back a website. Verify hosted hash routes,
assets, accessibility, data policy and the live deployment URL after cutover.
The weekly workflow remains unchanged and unqualified for unattended operation.
