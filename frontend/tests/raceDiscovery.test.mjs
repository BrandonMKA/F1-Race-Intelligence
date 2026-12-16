import test from 'node:test';
import assert from 'node:assert/strict';
import {discoverRaces,archiveCoverage} from '../src/utils/raceDiscovery.mjs';
const events=[{season:2024,round_number:8,event_name:'Monaco Grand Prix',lap_count:100,event_id:'2024-08-race'},{season:2025,round_number:8,event_name:'Monaco Grand Prix',lap_count:0,event_id:'2025-08-race'},{season:2026,round_number:1,event_name:'Australian Grand Prix',event_id:'2026-01-race'}];
test('search across name and year without mutating input',()=>{assert.deepEqual(discoverRaces(events,'monaco 2024'),[events[0]]);assert.equal(events[0].season,2024)});
test('descending race order and combined filters',()=>{assert.deepEqual(discoverRaces(events).map(e=>e.season),[2026,2025,2024]);assert.deepEqual(discoverRaces(events,'monaco','2025','results'),[events[1]])});
test('unknown coverage is not results only',()=>{assert.deepEqual(archiveCoverage(events),{total:3,timing:1,resultsOnly:1,unknown:1});assert.deepEqual(discoverRaces(events,'','all','results'),[events[1]])});
