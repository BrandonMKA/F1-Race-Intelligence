# Package 5 – production integration and controlled cutover

**Default: private/local only.** Installer does not touch database, measurements,
snapshots, recovery assets, Git history, active workflows or remote services.
Rights and release approval are unresolved. Do not upload any candidate or recovery
archive to the public GitHub repository until its separate distribution scope is
explicitly reviewed. Existing Vercel, Render and Neon remain in service.

## Installation and regression

Run the downloaded installer without flags first, then with `--apply` only if the
preview is correct. It modifies small identified source spans and adds new files.
Conflicts block the entire preflight. Unrelated edits and the roadmap are preserved.
Run Black/Ruff and the offline suite in the existing environment:

```sh
.venv/bin/python -m black pipeline/v2/{static_delivery,compact_release_audit,pages_gate,hosted_recovery,weekly_detail,production_qualification,deployment_closeout,release_policy,production_release,production_rollback,recovery_retention,legacy_retirement}.py tests/test_package5.py
.venv/bin/python -m ruff check .
.venv/bin/python -m unittest discover -s tests -p test_package5.py -v
.venv/bin/python -m pytest -m 'not legacy_db' -q
```

### Monaco exception and production staging

Production audit and stager allow **only** the pinned 2026 round 6 race digest
`2756ea1542d4298924273cb9224c1433901d8d1a8d883ca3452a268345c60f86`
to omit replay coordinates. Analytics, lap traces, other circuit manifests, every
partition, budget and existing snapshot/model checks remain mandatory. Other
private experiments may still use explicit private omissions; these cannot pass
production review.

First review the public website distribution rights independently of recovery.
Do not manufacture approvals. Only after actual owner clearance, write a local
JSON evidence record outside the website with these fields (not an approval
template to blindly fill):

- schema: 1; scope: website-distribution; approved: true
- candidate_id: exact private delivery report candidate_id
- candidate_sha256: independently qualified private candidate tree
- rights_evidence_sha256: hash of actual underlying rights/attribution evidence
- reviewed_by: reviewer identity

Use its separately recorded SHA-256. Run this command without `--apply` to
preview the distinct production-stage fingerprint. With `--apply` it creates a
new directory with site, delivery, audit, rights and summary; no existing site
is replaced.

```sh
.venv/bin/python -m pipeline.v2.production_release stage \
  --site .review/two-season-qualified/site \
  --report .review/two-season-qualified/delivery.json \
  --expected 490449b0f001c6b6dd3b01bd7393d96d2d3240b0e87beedd2bc4ae490bdcb067 \
  --rights .review/website-rights-approved.json \
  --rights-sha256 INDEPENDENT_RIGHTS_SHA256 \
  --output .review/production-candidate
```

The previous fingerprint is for the December qualified candidate only; a new
candidate requires new evidence. The stage does not make a release approval.
Re-run the existing production qualification/browser procedures for the **new exact
tree** (the current 47-race seed):
```sh
.venv/bin/python -m pipeline.v2.production_qualification --apply --offline-confirmed \
  --staged-production .review/production-candidate --expected-production FINAL_TREE_SHA256
```
Use the resulting evidence directory with `deployment_closeout --apply --evidence
EVIDENCE_DIR --staged-production .review/production-candidate`. The original
private qualification evidence remains unchanged. A future rolling season
requires a new seed and updated browser fixture coverage. Record all six clearances and their independent evidence hashes in the
existing Pages approval dossier (candidate_sha256, candidate_id, delivery,
approvals). For staged Package 5 candidates the rights_and_attribution evidence
hash in the final dossier must be the rights-decision JSON hash. Keep underlying
evidence and both records locally; no rights record is generated automatically.

When all approvals truly exist, the existing `pages_gate` verifies the dossier;
create an independently verified portable ZIP using:

```sh
.venv/bin/python -m pipeline.v2.production_release package \
  --site .review/production-candidate/site --expected FINAL_TREE_SHA256 \
  --dossier .review/approval.json --dossier-sha256 FINAL_DOSSIER_SHA256 \
  --output .review/candidate.zip --apply
```

Keep the ZIP and the pinned approval separately from the working site. The
package command roundtrips the archive and audits the restored tree. Retain
previous approved packages for rollback. Local staging/package never uploads.

## Inactive GitHub Pages workflow

Drafts in this directory are deliberately outside .github/workflows:
- v2-pages-artifact-draft.yml: manual artifact producer; verifies a separately
  approved candidate.zip from an owner-created release tag v2-site-ASSET_SHA256
  before it makes the two existing Pages artifacts.
- v2-pages-deployment-draft.yml: exact artifacts + owner dossier + website rights,
  explicit deployment gate, rollback/budget gates and hosted smoke checks.

**Do not move or push either draft yet.** Following separate owner authorization,
review precisely the workflow diff and repo variables; only then may the owner
configure the review environment, upload the exact reviewed transport and dispatch
the producer. The site tag is distinct from recovery tags. Pin the transport,
tree and dossier hashes using owner-controlled repository variables. The
existing local manual Pages workflow also receives the two additional owner gates
without being activated. The deployment workflow is separately manual, uses its artifact producer's run ID,
and checks the hosted entrypoint and manifest. Keep existing infrastructure
until hosted acceptance. Do not activate legacy ingest or modify its schedule.
No implementation here asserts GitHub cost/free-tier eligibility.

## Weekly recovery and rotation

v2-weekly-package5-draft.yml is the existing durable runner with an additional
independent V2_RECOVERY_DISTRIBUTION_APPROVED gate. Existing CLI also requires
this flag, all previous approval flags, --apply, exact source commit, a
positive storage budget and a verified branch/seed. The new flag attests
distribution of recovery archives, not websites. Future provider-derived data
must be within the reviewed scope; if rights change, stop automation. Monday
6am America/New_York and Tuesday retry remain DST-aware, skip duplicate success,
qualify isolated copies and independently download/restore before non-forced
pointer promotion. Pages deployment is never automatic. If a new race is
incomplete or a new window loses analytics, promotion fails.

Annual rotation removes completed out-of-window detail ONLY from the next
bundle. Historical analytics and pinned source/recovery packages remain intact.
The transition must be monotonic, at most one year per weekly cycle, and omitted
events must be historical, never either protected season. Existing acquisition
and local retention tools remain unchanged.

## Remote retention and rollback

`python -m pipeline.v2.recovery_retention --repo OWNER/REPO` previews only.
Adding --apply performs remote **GET/download** requests, independently restores
the seed and the latest three distinct analytical snapshots and reconstructs
their warehouses, and binds the retention proposal to the exact pointer head.
No remote deletion method is installed. Keep all assets unless separate owner
approval, capacity/retention policy and a verified restoration plan exist.
Same-snapshot revisions do not count twice. Orphan releases are not automatically
eligible for disposal.

`python -m pipeline.v2.production_rollback --help` describes the rollback
verification command. Give it the prior approved website package (transport,
candidate and dossier pins), matching recovery ZIP and independently pinned
recovery-entry JSON from hosted recovery history. It independently restores both
and reconstructs the prior full analytical snapshot. It produces a receipt,
not a deployment; separately authorize a new manual Pages dispatch of the
previous package through the same artifact/deploy gates. Never force a pointer
backward. Retain the currently deployed version until rollback smoke checks pass.

## Retirement

`python -m pipeline.v2.legacy_retirement --help` describes per-service evidence
gates. The owner must review a real hosted smoke result, production rollback,
and service-specific approval; Vercel also requires domain/traffic migration
and prior site retention, Render requires proof of no API consumers and jobs
migration, and Neon requires independent export/restore, backup/access and no
database consumers. The JSON dossier has schema 1, service, candidate_sha256,
and approvals (each contains approved, evidence_sha256 and reviewed_by).
The module never invokes a vendor mutation or makes retirement automatic.

## Validation boundary

Installer and synthetic fixture tests are separate from the user's actual
production data, provider access, hosted restoration, real rights review, costs,
manual visual/a11y review, and owner decisions. Do not treat a test pass as
publication or deletion authorization.
