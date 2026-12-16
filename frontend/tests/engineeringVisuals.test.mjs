import test from 'node:test';
import assert from 'node:assert/strict';
import {nearestSample,stintAt} from '../src/utils/engineeringVisuals.mjs';
test('nearest sample rejects gaps and retains zero',()=>{const samples=[{t:0,speed:0},{t:3,speed:200}];assert.equal(nearestSample(samples,.2).speed,0);assert.equal(nearestSample(samples,1),null);assert.equal(nearestSample(samples,NaN),null);});
test('stint boundary and remaining laps',()=>{const rows=[{lap:1,pit:false},{lap:2,pit:false},{lap:3,pit:true},{lap:4,pit:false}];assert.equal(stintAt(rows,1).remaining,1);assert.equal(stintAt(rows,3).pit,true);assert.equal(stintAt(rows,3).remaining,1);assert.equal(stintAt(rows,5),null);});
