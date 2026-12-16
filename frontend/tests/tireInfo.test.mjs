import {test} from 'node:test';
import assert from 'node:assert/strict';
import {tireInfo} from '../src/utils/tireInfo.mjs';
test('normalizes observed compounds and distinguishes wet weather tires',()=>{
  assert.equal(tireInfo(' soft ').symbol,'S');
  assert.equal(tireInfo('MEDIUM').symbol,'M');
  assert.equal(tireInfo('HARD').symbol,'H');
  assert.equal(tireInfo('INTERMEDIATE').symbol,'I');
  assert.equal(tireInfo('WET').symbol,'W');
});
test('missing and unknown compounds are not invented',()=>{
  for(const value of [null,undefined,'UNKNOWN','prototype','toString',''])assert.equal(tireInfo(value).key,'unknown');
});
