# D.3 — Race entry ingestion integrity

The existing V2 warehouse uses `(season, round_number, session_name,
 driver_code)` as the race-result key, not a racing number. Jolpica already
 uses the result-level `number`, not `permanentNumber`. Legacy imports leave
 unknown race numbers null; existing reviewed session evidence remains the
 mechanism for correcting historical entries. No schema migration is needed.

FastF1 transforms now reject ambiguous entry evidence before dropping duplicate
rows or coercing malformed numbers to null. Warehouse preparation also verifies
known lap numbers against the race roster before transactional replacement.
Known numbers can change or be reassigned in another session. Unknown numbers
are not guessed; a known lap number with no matching roster evidence is rejected.
The existing three-character code remains the canonical identity in V2; alias
resolution for a driver whose code itself changes is outside this package.

Source-export validation: 15 focused transformation and identity tests passed.
Two additional warehouse integration regressions are included; the warehouse
suite could not collect because DuckDB is absent from the export environment.
Ruff, Black, real provider acquisition and live data validation are pending.
No data, snapshot, acquisition, deployment or Git changes were executed.

Before installation ensure acquisition and other writers are inactive. Run the
full offline suite and formatting checks on the local repository. The reviewed
historical snapshot/model promotion and qualified automatic expired-season
cleanup remain subsequent packages; no deletion has been authorized here.
