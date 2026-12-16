import test from 'node:test';
import assert from 'node:assert/strict';
import {baseline,simulate} from '../src/utils/strategy.mjs';
const args={distance:4,base:80,loss:20,stints:[{start:1,compound:'M'},{start:3,compound:'M'}],compounds:{M:{offset:0,degradation:1}}};
test('pit loss and age reset',()=>{const m=simulate(args);assert.equal(m.total,342);assert.deepEqual(m.rows.map(r=>r.age),[0,1,0,1]);assert.equal(m.stops,1)});
test('zero loss and no degradation',()=>{assert.equal(simulate({...args,loss:0,compounds:{M:{offset:0,degradation:0}}}).total,320)});
test('reject invalid boundaries',()=>{assert.throws(()=>simulate({...args,stints:[{start:1,compound:'M'},{start:1,compound:'M'}]}))});
test('reject unknown compound and negative degradation',()=>{assert.throws(()=>simulate({...args,compounds:{}}));assert.throws(()=>simulate({...args,compounds:{M:{offset:0,degradation:-1}}}))});
test('median excludes unknown flags and missing times',()=>{const rows=[80,90,100].map(v=>({driver_code:'A',pit_in:false,pit_out:false,lap_time_ms:v*1000}));assert.deepEqual(baseline([...rows,{...rows[0],pit_in:null},{...rows[0],lap_time_ms:null}],'A'),{count:3,seconds:90});assert.equal(baseline(rows,'B').seconds,null)});
