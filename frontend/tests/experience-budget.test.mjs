import test from 'node:test';
import assert from 'node:assert/strict';
import {evaluateBudget} from '../scripts/experience-budget.mjs';
const resource=(gzipEstimateBytes)=>({gzipEstimateBytes,decodedBytes:gzipEstimateBytes*2});
test('inclusive decimal compressed budget and LCP threshold',()=>assert.equal(evaluateBudget([resource(1_000_000),resource(1_000_000)],2500).withinBudget,true));
test('counts repeated responses and rejects excessive payload',()=>assert.equal(evaluateBudget([resource(1_000_001),resource(1_000_001)],1000).payloadPassed,false));
test('missing or late LCP fails rather than passing',()=>{for(const lcp of [null,0,NaN,2501])assert.equal(evaluateBudget([resource(1)],lcp).lcpPassed,false);});
test('missing and malformed byte evidence fails',()=>{for(const r of [[],[resource(-1)],[resource(NaN)]])assert.throws(()=>evaluateBudget(r,1));});
