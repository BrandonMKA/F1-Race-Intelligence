import {test} from 'node:test';
import assert from 'node:assert/strict';
import {joinPoints,advanceClock,driverState,lapState,outcome} from '../src/utils/replayContinuity.mjs';
import {atTime} from '../src/utils/circuit.mjs';
test('joins adjacent windows without resetting clock or duplicating boundary samples',()=>{
 const points=joinPoints([{offset:0,traces:[{code:'ABC',points:[{t:299.8,x:1,y:2},{t:300,x:2,y:3}]}]},{offset:300,traces:[{code:'ABC',points:[{t:0,x:2,y:3},{t:.2,x:3,y:4}]}]}],'ABC');
 assert.equal(points.length,3);assert.ok(Math.abs(atTime(points,300.1).x-2.5)<1e-8);
});
test('does not bridge a missing data interval',()=>{const p=joinPoints([{offset:0,traces:[{code:'ABC',points:[{t:298,x:1,y:2}]}]},{offset:300,traces:[{code:'ABC',points:[{t:2,x:2,y:3}]}]}],'ABC');assert.equal(atTime(p,300),null);});
test('holds clock at an unbuffered boundary and resumes when ready',()=>{assert.equal(advanceClock(299.5,2,600,300,new Set([0])),299.999);assert.equal(advanceClock(299.999,1,600,300,new Set([0,1])),300.999);assert.equal(advanceClock(599,2,600,300,new Set([1])),600);});
test('retirement requires archived outcome and no later trace',()=>{const state={status:'Retired',observed:false,hasPast:true,hasFuture:false,complete:true,atEnd:false};assert.equal(driverState(state),'DNF · last trace ended');assert.equal(driverState({...state,hasFuture:true}),'Location unavailable');assert.equal(driverState({...state,complete:false}),'Location unavailable');assert.equal(driverState({...state,status:'Finished'}),'Location unavailable');assert.equal(driverState({...state,observed:true}),'On trace');});
test('lap status distinguishes gaps from a terminal outcome',()=>{assert.equal(lapState({recorded:false},5,8,'Retired'),'Not observed');assert.equal(lapState({recorded:false},9,8,'Retired'),'DNF · past last recorded lap');assert.equal(lapState({recorded:false},9,8,'Finished'),'Not observed');assert.equal(outcome('+1 Lap').kind,'finished');assert.equal(outcome('Disqualified').label,'DSQ');});
