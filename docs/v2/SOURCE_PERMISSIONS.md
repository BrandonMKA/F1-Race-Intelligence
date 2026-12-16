# Phase 10.6 — Source permissions and attribution (R13)

Status: review inventory implemented; public distribution NOT approved. Reviewed
2026-12-14. This is an engineering risk register, not legal advice or permission.

| Source | Dependency | Review evidence | Status |
|---|---|---|---|
| Jolpica | Results and laps | https://github.com/jolpica/jolpica-f1/blob/main/TERMS.md | Confirm current terms, upstream scope, attribution, noncommercial and share-alike conditions before redistribution |
| OpenF1 | Timing, stints, car data, coordinates | https://openf1.org/docs/ | Free historical access does not establish upstream bulk redistribution permission |
| FastF1 | Historical sessions and timing | https://github.com/theOehrly/Fast-F1/blob/main/LICENSE | MIT software license does not itself license downloaded measurements |
| Legacy PostgreSQL | Imported history | Original acquisition and rights records | Unresolved lineage; blocked |
| Formula 1 | Timing, marks, graphics, statistics | https://www.formula1.com/en/information/guidelines.4EOKE9RRqevL4niTK9kWyt | Guidelines restrict substantial reproduction and branding; obtain applicable advice/permission |
| Derived analytics | Models, charts, tracks | Trace all input dependencies | Not automatically exempt by transformation |
| Artwork and fonts | Including garage.jpg, icons, car art | Original author, source, license and modifications | Review each asset; no blanket clearance |

## Proposed attribution (not authorization)

Data sources used in local research: Jolpica-F1 (https://github.com/jolpica/jolpica-f1),
OpenF1 (https://openf1.org), and FastF1 (https://docs.fastf1.dev). Historical records
may include legacy imports. Analysis and visualizations are independently produced.
This project is unofficial and is not associated with the Formula 1 companies.
Confirm exact required notices, licenses, source-specific credit and trademark
compliance before public use. Review the project name and favicon too.

## Evidence record per dataset or asset

Record dataset/asset identifier, version or SHA-256, all upstream sources,
terms URL and review date, license text/version, explicit permitted scope,
permission reference if needed, attribution text, modification notice,
redistribution obligations, reviewer and decision. A missing item blocks release.
Do not commit private correspondence or credentials. Do not change the snapshot
public_release_authorized flag just because the inventory runs successfully.

## Qualification

Run `python -m pipeline.v2.rights_inventory --report-only` against a built site.
For private review use `--build .review/static-delivery`. Run the existing release
audit separately for checksums and build integrity. The inventory never clears the
existing release gate and does not publish or alter any datasets. Source labels are
coarse; mixed sources, legacy imports, assets and model inputs require manual review.
Do not upload private archives to public CI artifacts. Review repository history
and existing legacy workflows before any public release. Keep acquisition unchanged.

Fallback: a clearly labelled synthetic-data demonstration with original/licensed
assets can showcase engineering without redistributing the historical archive.
Do not represent synthetic data as recorded racing measurements.

## Review on 2026-12-15

The current base has 183 legacy PostgreSQL races, one FastF1, one Jolpica and eleven combined Jolpica and OpenF1 races. Check the detailed measurement sources separately. [Jolpica terms](https://github.com/jolpica/jolpica-f1/blob/main/TERMS.md) identify CC BY-NC-SA 4.0 conditions. Record exact attribution, applicable share-alike terms, modifications and noncommercial scope before distribution. [OpenF1 access](https://openf1.org/docs/) and the [FastF1 software license](https://github.com/theOehrly/Fast-F1/blob/master/LICENSE) leave redistribution of third-party measurements unresolved. Review the [Formula 1 guidelines](https://www.formula1.com/en/information/guidelines.4EOKE9RRqevL4niTK9kWyt) for substantial timing and results reproduction and use of marks. Trace the legacy export, models, derived tracks and summaries to their inputs. Verify artwork provenance for garage.jpg, hero-car.svg, favicon and icons. No clearance was recorded for site, Actions or archive distribution.
