# F1 Race Intelligence 2.0 — Requirements
Status: proposed baseline, 2026-12-14. Owner: repository maintainer. This is a living specification; changes require a documented rationale and roadmap update.

## Product goals
Personal motorsport research tool and public portfolio demonstration. Rich historical analysis, reproducible data engineering, engaging race visualization. No paid infrastructure required; no accounts, commercial service, or guaranteed live timing.
## Mandatory requirements
| ID | Requirement | Acceptance |
|---|---|---|
| R01 | $0 recurring hosting target | Public Pages + standard public Actions; no paid APIs, runners, storage or services; owner reviews billing settings before release |
| R02 | Independent public deployment | No runtime Vercel/Neon/API dependency; published site works when upstream providers unavailable |
| R03 | Monday refresh | Scheduled Monday 6am America/New_York where supported, otherwise DST-aware UTC scheduling; manual dispatch and Tuesday recovery; show actual freshness; not an exact-time SLA |
| R04 | Safe publication | Validate complete candidate snapshot, atomic deployment, retain last good release on failure, rollback documented |
| R05 | Local full analysis | Reproducible Python environment, DuckDB/Parquet and CLI; optional local API only if justified |
| R06 | Storage control | Public build target 250 MB, warning 350 MB, hard fail 500 MB; per-feature budgets in architecture; no raw telemetry or generated caches in git |
| R07 | Traceability | Source, session, schema version, generation time, checksums, quality results and model versions recorded |
| R08 | Accessible interface | Responsive keyboard navigation, visible focus, WCAG 2.2 AA target, reduced-motion support, readable charts and text alternatives |
| R09 | Performance | Initial route <= 2 MB compressed target; lazy load charts and session data; target LCP <= 2.5s under documented mobile test conditions |
| R10 | Honest analytics | Clearly label observed, derived, modeled and unavailable data; no claims of live feed or official affiliation; explain uncertainty |
| R11 | Security | No secrets in client or public data, minimal workflow permissions, pinned dependencies/actions, validated inputs and untrusted data |
| R12 | Documentation | README links requirements, architecture, roadmap, runbook, source/metric definitions; update status and test evidence per phase |
| R13 | Data rights | Review source terms and redistribution rights before publishing each dataset; attribution and license manifest; keep restricted data local only |
| R14 | Reliability | Idempotent incremental refresh, bounded retries/timeouts, schema checks, duplicate checks, alerts and explicit stale states |
| R15 | Browser compatibility | Test current Chrome, Safari, Firefox; deep links and project base path work on Pages |
| R16 | Animation | Smooth meaningful transitions and replay; no forced scrolling or motion that blocks interaction; reduced-motion equivalent |
| R17 | Session-specific driver numbers | Driver codes remain independent of race numbers; number changes and reassignment across sessions are supported without global renumbering |
| R18 | Race entry integrity | Reject contradictory known roster/lap numbers before deduplication or warehouse replacement; preserve unknown legacy numbers and reviewed evidence |
| R19 | Rolling advanced retention | Rotate only after validated new-season ingestion and approved promotion; physically exclude expired advanced data from new public distributions |
| R20 | Sustainable local retention | Automatically retire unnecessary expired recordings under an explicitly approved, qualified policy; protect historical analytics, model inputs, unique evidence and current plus two verified predecessors; audit actual reclaimed bytes |
| R21 | Storage objective | Aim for approximately 1 GB local measured data without destroying required data; retain R06 public budgets |
## Feature scope
Core: season calendar, race results, standings, driver/team profiles, head-to-head, lap pace, tire stints, pit analysis, track maps, race timeline, freshness and provenance.
Advanced: selected telemetry overlays, corner comparison, animated historical replay, strategy sandbox, qualifying/race probabilities, championship scenarios, backtests, pipeline health and methodology.
Conditional: richer telemetry archives, weather correlations, safety-car scenarios, historical eras. Each depends on source coverage, rights, storage and validation.
Out of scope: live timing guarantees, accounts, payments, public server-side compute, proprietary feeds, unlimited raw history.
## Definition of done
Tests pass; acceptance IDs traced to evidence; budgets measured; accessibility and error states checked; source rights verified; documentation and roadmap updated. No feature marked completed on design alone.
