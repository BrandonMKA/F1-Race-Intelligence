import { test } from 'node:test';
import assert from 'node:assert/strict';
import { adaptRace } from '../src/api/snapshotAdapter.js';
const results = [{driver_code:'ABC',constructor_name:'Team',finish_position:1,points:25}];
const laps = [{driver_code:'ABC',lap_number:1,lap_time_ms:90000,stint_number:1,compound:'SOFT'}];
const summary = {event:{result_count:1,lap_count:1},results,analytics:{constructors:[{constructor_name:'Team',points:25}],fastest_laps:laps,position_gains:[],stints:[{driver_code:'ABC',stint_number:1,compound:'SOFT',start_lap:1,end_lap:1,observed_laps:1}]}};
test('maps publication to dashboard fields',()=>{ const r=adaptRace(summary,laps); assert.equal(r.results[0].driver_id,'ABC'); assert.equal(r.fastestLaps[0].position,1); assert.equal(r.constructors[0].total_points,25); assert.equal(r.stints[0].average_lap_time_ms,90000); });
test('rejects row mismatch',()=>assert.throws(()=>adaptRace(summary,[]),/row counts/));
test('results only stays empty',()=>{ const s={...summary,event:{result_count:1,lap_count:0},analytics:{...summary.analytics,stints:[],fastest_laps:[]}}; assert.deepEqual(adaptRace(s,[]).laps,[]); });
