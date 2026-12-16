import test from 'node:test';
import assert from 'node:assert/strict';
import { standings, seasonSummary, battleSeries, finishHistory } from '../src/utils/battle.mjs';
const data = {
  drivers: ['A', 'B', 'C'].map((key) => ({ name: key, key })),
  frames: [
    { round: 1, drivers: { B: 0 } },
    { round: 3, drivers: { A: 8, B: 8, C: 3 } },
    { round: 4, drivers: { A: 8, B: 12, C: 5 } },
  ],
};
test('shared ranks and missing rounds survive playback', () => {
  const frames = standings(data, 'drivers');
  assert.deepEqual(
    frames.map((f) => f.rows.map((r) => r.rank)),
    [[1], [1, 1, 3], [1, 2, 3]],
  );
  assert.deepEqual(seasonSummary(frames), { leaders: 2, close: 0, last: 4 });
  assert.deepEqual(battleSeries(frames, 'A', 'B'), [
    { round: 1, gap: null },
    { round: 3, gap: 0 },
    { round: 4, gap: -4 },
  ]);
});
test('team grid and finish each use best valid result, missing grid stays unknown', () => {
  const rows = finishHistory([
    { event_id: 'a', round_number: 2, grid_position: 0, finish_position: 3 },
    { event_id: 'b', round_number: 1, grid_position: 3, finish_position: 9 },
    { event_id: 'b', round_number: 1, grid_position: 8, finish_position: 1 },
  ]);
  assert.deepEqual(
    rows.map((r) => [r.grid, r.finish]),
    [
      [3, 1],
      [null, 3],
    ],
  );
});
