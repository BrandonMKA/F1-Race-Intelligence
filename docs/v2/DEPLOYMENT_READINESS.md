# Phase 10.8 — Deployment readiness (local only)

Do not publish private review builds. Existing release_audit deliberately blocks publication.
This package binds technical review to exact build bytes, not a mutable directory name.
Run from the repository root after acquisition finishes and a clean build is qualified:

    python -m pipeline.v2.deployment_plan > local-data/deployment-candidate.json
    python -m pipeline.v2.deployment_plan --compare local-data/deployment-candidate.json

Exit zero means technical checks and optional identity comparison passed, NOT permission.
Keep reports local. A changed file requires renewed review. The fingerprint is not a signature.
Do not modify the build while reviewing it. This tool does not prevent later changes.

## Release checklist (all pending until documented)

- Source-specific permissions including derived data and artwork; owner approval of exact dataset.
- Production static detail delivery, or clearly disclosed approved demonstration alternative.
- Browser, accessibility, performance and dependency/security evidence for exact candidate.
- GitHub Pages eligibility, Actions budget and repository visibility reviewed by owner.
- Durable approved backup independent of expiring Actions artifacts; restore rehearsal.
- Verify project-relative paths and hash routing on the actual hosted URL.
- Only then implement a publication workflow with protected environment, least privilege,
  explicit dispatch, immutable reviewed artifact and rollback to a previously approved artifact.

No deploy workflow is installed yet: the existing audit has no authorized release path.
No repository settings, branch, hosted workflow, data or build files are changed.
If rights cannot be obtained, qualify a separate clearly labeled synthetic demo instead.
