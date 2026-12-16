import assert from 'node:assert/strict';
import test from 'node:test';
import {permits, withCapabilities} from '../src/api/capabilities.mjs';
import {loadPackedTrace} from '../src/utils/packedTelemetry.mjs';
import {loadIndex} from '../src/api/trackData.mjs';

const races = [2024,2025,2026,2027].map(season => ({
  season, session_name:'Race', round_number:1, event_id:season+'-01-race',
  result_count:season === 2027 ? 0 : 20,
}));
const manifest = {snapshot_id:'abc', delivery:{snapshot_id:'abc', version:1, profile:'public',
  seasons:[2025,2026], telemetry:['2025-01-race'], replay:['2026-01-race']}};

test('offseason, missing channels, and excluded links fail before network access', async t => {
  const [old,previous,current,future] = withCapabilities(races,manifest);
  assert.match(old.capabilities.reason,/2025 and 2026/);
  assert.ok(permits(previous,'telemetry') && !permits(previous,'replay'));
  assert.ok(permits(current,'replay') && !permits(current,'telemetry'));
  assert.ok(!permits(future,'replay') && permits(old,'pace'));
  const fetch = t.mock.method(globalThis,'fetch',()=>assert.fail('unexpected request'));
  await assert.rejects(loadPackedTrace('/',old,'NOR',1),/2025/);
  await assert.rejects(loadIndex(old),/2025/);
  assert.equal(fetch.mock.callCount(),0);
});

test('local history, explicit review, missing, stale and out-of-window indexes', () => {
  const old = races[0].event_id;
  const [local] = withCapabilities(races, manifest, true);
  assert.ok(local.capabilities.replay);
  const [review,other] = withCapabilities(races,{...manifest, delivery:{
    ...manifest.delivery, profile:'review', replay:[old], telemetry:[],
  }});
  assert.ok(review.capabilities.replay && !other.capabilities.telemetry);
  for (const change of [{snapshot_id:'stale'},{replay:[old]},{seasons:[2024,2025]}]) {
    const rows = withCapabilities(races,{...manifest,delivery:{...manifest.delivery,...change}});
    assert.ok(rows.every(e=>!e.capabilities.replay && !e.capabilities.telemetry));
    assert.match(rows[0].capabilities.reason,/stale/);
  }
  assert.ok(!withCapabilities(races,{})[2].capabilities.replay);
});
