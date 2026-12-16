import {test} from 'node:test';
import assert from 'node:assert/strict';
import {buildTiming,timingAt,timingOrder,formatLap} from '../src/utils/unifiedTiming.mjs';
const row=(code,lap,ms,position)=>({driver_code:code,lap_number:lap,lap_time_ms:ms,position,compound:'MEDIUM'});
test('same elapsed clock updates drivers independently at estimated lap completions',()=>{
 const m=buildTiming([row('AAA',2,90000,1),row('AAA',1,80000,2),row('BBB',1,85000,1)]);
 assert.equal(timingAt(m.get('AAA'),79.9),null);
 assert.equal(timingAt(m.get('AAA'),80).lap,1);
 assert.equal(timingAt(m.get('BBB'),80),null);
 assert.equal(timingAt(m.get('BBB'),85).lap,1);
 assert.equal(timingAt(m.get('AAA'),170).position,1);
});
test('missing lap, invalid duration and duplicate record stop reconstruction',()=>{
 const m=buildTiming([row('AAA',1,80000,1),row('AAA',3,80000,1),row('BBB',1,null,1),row('BBB',2,80000,1),row('CCC',1,80000,1),row('CCC',1,80000,2)]);
 assert.equal(timingAt(m.get('AAA'),500).lap,1);
 assert.equal(timingAt(m.get('BBB'),500),null);
 assert.equal(timingAt(m.get('CCC'),500),null);
});
test('missing positions stay unknown and ties do not invent rank',()=>{
 const m=buildTiming([row('AAA',1,80000,null),row('BBB',1,80000,2),row('CCC',1,80000,2)]);
 const rows=['AAA','CCC','BBB'].map(code=>({code,timing:timingAt(m.get(code),80)})).sort(timingOrder);
 assert.deepEqual(rows.map(r=>r.code),['BBB','CCC','AAA']);
 assert.deepEqual(rows.map(r=>r.timing.position),[2,2,null]);
 assert.equal(formatLap(81234),'1:21.234');
 assert.equal(formatLap(null),'—');
});
