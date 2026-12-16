import test from 'node:test';
import assert from 'node:assert/strict';
import { raceMatrix, paceBand } from '../src/utils/raceMatrix.mjs';
const lap = (ms, other = {}) => ({
  lap_number: 2,
  lap_time_ms: ms,
  pit_in: false,
  pit_out: false,
  ...other,
});
test('reference requires three known non-pit rows and excludes ambiguous duplicates', () => {
  const data = [
    [lap(90000)],
    [lap(81000)],
    [lap(80000)],
    [lap(79000, { pit_out: true })],
    [lap(73000, { pit_in: null })],
    [lap(60000), lap(62000)],
  ].map((rows, i) => ({ rows, finish_position: 6 - i }));
  const m = raceMatrix(data);
  assert.equal(m.reference.get(2), 81000);
  assert.equal(m.drivers[0].cells.get(2), null);
  assert.equal(m.best.ms, 73000);
  assert.equal(raceMatrix(data.slice(1)).reference.size, 0);
  assert.equal(raceMatrix([]).count, 0);
});
test('pace scale separates pits, missing data and uncertainty', () => {
  assert.deepEqual(
    [79000, 79749, 79750, 80250, 80251, 81000, null].map((ms) => paceBand(lap(ms), 80000)),
    ['quick', 'fast', 'even', 'even', 'slow', 'late', 'unknown'],
  );
  assert.equal(paceBand(undefined, 80000), 'missing');
  assert.equal(paceBand(lap(90000, { pit_in: true }), null), 'pit');
  assert.equal(paceBand(lap(90000, { pit_out: null }), 80000), 'unknown');
});
test('inclusive reference can use incomplete pit flags without claiming clean laps', () => {
  const rows = [80000, 81000, 85000].map((ms) => ({ rows: [lap(ms, { pit_in: null })] }));
  assert.equal(raceMatrix(rows, false).reference.get(2), 81000);
  assert.equal(raceMatrix(rows, true).reference.size, 0);
  assert.equal(paceBand(rows[0].rows[0], 81000, false), 'quick');
});
