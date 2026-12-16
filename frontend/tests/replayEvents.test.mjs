import test from 'node:test';
import assert from 'node:assert/strict';
import {buildEvents,eventsAt} from '../src/utils/replayEvents.mjs';
import {buildTiming} from '../src/utils/unifiedTiming.mjs';
const laps=[{driver_code:'AAA',lap_number:1,lap_time_ms:80000,position:4,compound:'SOFT',pit_in:null},{driver_code:'AAA',lap_number:2,lap_time_ms:90000,position:2,compound:'MEDIUM',pit_in:true,pit_out:false},{driver_code:'AAA',lap_number:4,lap_time_ms:90000,position:1,pit_in:true}];
test('events use reconstructed completed laps, not future or missing laps',()=>{const e=buildEvents(buildTiming(laps),laps);assert.equal(e.length,3);assert.equal(eventsAt(e,169).length,0);assert.equal(eventsAt(e,170).length,3);assert.equal(eventsAt(e,0).length,0);assert.ok(e.every(x=>x.lap===2));assert.ok(e.some(x=>x.label.includes('+2 places')));});
test('unknown flags do not imply a pit stop',()=>{const r=[{driver_code:'AAA',lap_number:1,lap_time_ms:80000,pit_in:null,pit_out:false}];assert.deepEqual(buildEvents(buildTiming(r),r),[]);});
