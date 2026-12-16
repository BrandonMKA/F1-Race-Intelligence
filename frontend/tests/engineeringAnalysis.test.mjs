import test from 'node:test';
import assert from 'node:assert/strict';
import {analyze} from '../src/utils/engineeringAnalysis.mjs';
test('time weighted signals and acceleration',()=>{const r=analyze([{t:0,speed:36,brake:0,throttle:100,n_gear:1},{t:1,speed:72,brake:100,throttle:0,n_gear:2},{t:2,speed:36}]);assert.equal(r.observed,2);assert.equal(r.brakeShare,.5);assert.equal(r.throttleShare,.5);assert.equal(r.peakAcceleration,10);assert.equal(r.peakDeceleration,10);assert.equal(r.meanSpeed,54);assert.equal(r.gears[1],1);});
test('missing signals and long gaps excluded',()=>{const r=analyze([{t:0,speed:null},{t:2,speed:100},{t:2.5,speed:100}]);assert.equal(r.observed,.5);assert.equal(r.brakeShare,null);assert.equal(r.gearKnown,0);assert.equal(r.meanSpeed,100);});
test('empty observations remain unknown',()=>{const r=analyze([]);assert.equal(r.topSpeed,null);assert.equal(r.peakAcceleration,null);assert.equal(r.throttleShare,null);});
