import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { checkedJSON, summaryCache } from '../src/api/snapshotCache.mjs';
test('summary cache enforces byte and item limits and refreshes recent entries', () => {
  const c = summaryCache(2, 10);
  c.put('a', 1, 4);
  c.put('b', 2, 4);
  assert.equal(c.get('a'), 1);
  c.put('c', 3, 2);
  assert.equal(c.get('b'), undefined);
  c.put('d', 4, 8);
  assert.equal(c.get('a'), undefined);
  c.put('d', 5, 10);
  assert.equal(c.get('c'), undefined);
  c.put('e', 6, 11);
  assert.equal(c.get('e'), undefined);
  assert.equal(c.get('d'), 5);
});
test('partition verification detects same-size changes and truncation', async () => {
  const bytes = Buffer.from('[1]');
  const meta = { bytes: 3, sha256: createHash('sha256').update(bytes).digest('hex') };
  assert.deepEqual(await checkedJSON(bytes, meta), [1]);
  await assert.rejects(checkedJSON(Buffer.from('[2]'), meta), /checksum/);
  await assert.rejects(checkedJSON(Buffer.from('[]'), meta), /size/);
});
import { budget } from '../buildBudget.mjs';
test('review build thresholds use decimal MB and stop at the boundary', () => {
  assert.equal(budget(250e6), 'within target');
  assert.equal(budget(250e6 + 1), 'above target');
  assert.equal(budget(350e6), 'warning');
  assert.throws(() => budget(500e6), /cutoff/);
});
