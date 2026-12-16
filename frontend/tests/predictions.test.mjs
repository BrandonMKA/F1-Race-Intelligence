import {test} from 'node:test';
import assert from 'node:assert/strict';
import {forecast,evaluate,train,priorEvents} from '../src/utils/predictions.mjs';
const race=(a,b)=>({results:[{driver_code:'A',finish_position:a},{driver_code:'B',finish_position:b}]});
test('requires two observations',()=>assert.equal(forecast([race(1,2)],['A'])[0].score,null));
test('ranks prior form',()=>assert.equal(forecast([race(1,2),race(1,2)],['A','B'])[0].code,'A'));
test('evaluation uses only earlier races',()=>assert.equal(evaluate([race(1,2),race(1,2),race(2,1)],1,2,3).mae,1));
test('holdout metrics available',()=>assert.equal(train(Array.from({length:8},()=>race(1,2)),['A']).test.mae,0));
test('excludes target and later rounds',()=>assert.deepEqual(priorEvents([{season:2026,round_number:3},{season:2026,round_number:1},{season:2025,round_number:1}],{season:2026,round_number:3}).map(e=>e.round_number),[1]));
