import test from 'node:test';
import assert from 'node:assert/strict';
import { raceMetrics, median, series, segments, clock } from '../src/utils/raceMetrics.mjs';
const result={driver_code:'ABC',grid_position:0,finish_position:1};
test('unknown pit flags excluded from clean median',()=>{const [d]=raceMetrics([{driver_code:'ABC',lap_number:1,lap_time_ms:90000,pit_in:null,pit_out:false},{driver_code:'ABC',lap_number:2,lap_time_ms:92000,pit_in:false,pit_out:false}],[result]);assert.equal(d.median,92000);assert.equal(d.clean,1);assert.equal(d.gain,null)});
test('results only preserves unknown timing',()=>{const [d]=raceMetrics([],[result]);assert.equal(d.fastest,null);assert.deepEqual(d.sectors,[null,null,null]);assert.equal(d.median,null)});
test('missing points break trace',()=>{const points=series([{lap_number:1,position:2},{lap_number:3,position:4},{lap_number:4,position:null}],'position',1,4);assert.deepEqual(points.map(p=>p.value),[2,null,4,null]);assert.equal(segments(points).length,2)});
test('sector minima and pit counts',()=>{const [d]=raceMetrics([{driver_code:'ABC',lap_number:1,sector_1_ms:20000,pit_in:true},{driver_code:'ABC',lap_number:2,sector_1_ms:19000,pit_in:null}],[result]);assert.equal(d.sectors[0],19000);assert.equal(d.pitIn,1);assert.equal(d.pitKnown,1)});
test('median and clock handle absent values',()=>{assert.equal(median([null,0,2,4]),3);assert.equal(clock(null),'—');assert.equal(clock(91234),'1:31.234')});
