import test from 'node:test';
import assert from 'node:assert/strict';
import {teamColor,cameraBox} from '../src/utils/replayCamera.mjs';
test('team colors are stable and unknown teams are neutral',()=>{
  assert.equal(teamColor('Scuderia Ferrari'),'#e80020');
  assert.equal(teamColor('McLaren Mercedes'),'#ff8700');
  assert.equal(teamColor('Racing Bulls'),'#7794ed');
  assert.equal(teamColor(null),'#9ca3af');
  assert.equal(teamColor('Unknown'),'#9ca3af');
});
test('camera clamps to map bounds and never invents a location',()=>{
  assert.equal(cameraBox([380,220]),'190 110 380 220');
  assert.equal(cameraBox([0,0]),'0 0 380 220');
  assert.equal(cameraBox([760,440]),'380 220 380 220');
  assert.equal(cameraBox(null),'0 0 760 440');
  assert.equal(cameraBox([NaN,20]),'0 0 760 440');
});
