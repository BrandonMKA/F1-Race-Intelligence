import test from 'node:test';
import assert from 'node:assert/strict';
import {atTime,projection,tracePath,validateWindow} from '../src/utils/circuit.mjs';
const points=[{t:0,x:1,y:2},{t:1,x:3,y:4},{t:4,x:8,y:9}];
test('interpolates only within bounded gaps',()=>{assert.deepEqual(atTime(points,.5),{t:.5,x:2,y:3});assert.equal(atTime(points,2),null);assert.equal(atTime(points,5),null);assert.equal(atTime(points,-1),null);});
test('exact samples retained',()=>assert.deepEqual(atTime(points,4),points[2]));
test('path breaks at gaps',()=>assert.equal(tracePath(points,p=>[p.x,p.y]),'M1 2 L3 4 M8 9'));
test('projection preserves aspect ratio',()=>{const p=projection([{points}]);assert.equal(Math.abs(p(points[1])[0]-p(points[0])[0]),Math.abs(p(points[1])[1]-p(points[0])[1]));});
test('stale digest rejected',()=>assert.throws(()=>validateWindow({schema_version:1,event_id:'x',race_digest:'old'},{event_id:'x',digest:'new'},'AAA',5)));
