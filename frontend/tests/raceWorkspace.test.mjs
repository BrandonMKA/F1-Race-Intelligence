import assert from 'node:assert/strict';
import test from 'node:test';
import {resolveWorkspace} from '../src/utils/raceWorkspace.mjs';
const historical = {capabilities:{telemetry:false,replay:false,reason:'Public recordings cover 2025 and 2026.'}};
const advanced = {capabilities:{telemetry:true,replay:true}};
test('historical deep links fall back with explicit policy reason',()=>{
  const result=resolveWorkspace(historical,42,'replay');
  assert.equal(result.workspace,'pace');
  assert.match(result.notice,/2025 and 2026/);
  assert.ok(!result.available.some(([id])=>id==='replay'||id==='telemetry'));
});
test('classification-only timing links explain missing observations',()=>{
  for(const [view,legacy] of [['pace',false],['strategy',false],[null,true]]){
    const result=resolveWorkspace(historical,0,view,legacy);
    assert.equal(result.workspace,'overview');
    assert.match(result.notice,/lap records/);
  }
});
test('valid views and legacy strategy links are preserved',()=>{
  for(const view of ['overview','pace','telemetry','replay','strategy','predictions']){
    assert.equal(resolveWorkspace(advanced,42,view).workspace,view);
    assert.equal(resolveWorkspace(advanced,42,view).notice,'');
  }
  assert.equal(resolveWorkspace(advanced,42,'replay',true).workspace,'strategy');
});
test('invalid route and default route are distinct',()=>{
  assert.equal(resolveWorkspace(historical,42,null).notice,'');
  assert.match(resolveWorkspace(historical,42,'unknown').notice,/does not exist/);
});
