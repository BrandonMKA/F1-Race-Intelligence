import test from 'node:test';
import assert from 'node:assert/strict';
import { pitWindow, stopDuel, simulate } from '../src/utils/strategy.mjs';
import { correlation, report, entries, distribution, exportRows } from '../src/utils/research.mjs';
import { distanceReview, stintTrend } from '../src/utils/distanceReview.mjs';
import { pathInsights } from '../src/utils/circuitProfiles.mjs';
import { buildTiming } from '../src/utils/unifiedTiming.mjs';

const plan = {
  distance: 12,
  base: 80,
  loss: 18,
  compounds: { M: { offset: 0, degradation: 0.2 }, H: { offset: 0.4, degradation: 0.05 } },
  stints: [
    { start: 1, compound: 'M' },
    { start: 6, compound: 'H' },
  ],
};

test('pit window matches every legal one- and two-stop strategy', () => {
  for (const stints of [plan.stints, [...plan.stints, { start: 9, compound: 'M' }]]) {
    const w = pitWindow({ ...plan, stints });
    const totals = [];
    for (let i = 2; i <= plan.distance; i++)
      for (let j = i + 1; j <= (stints.length === 2 ? plan.distance + 1 : plan.distance); j++) {
        const steps = stints.map((s, k) => ({ ...s, start: [1, i, j][k] }));
        totals.push(simulate({ ...plan, stints: steps }).total);
      }
    assert.ok(Math.abs(Math.min(...totals) - w.best.total) < 1e-9);
    assert.ok(w.near.includes(w.best));
    assert.ok(w.choices.every((c) => !c.second || c.first < c.second));
  }
  assert.equal(
    pitWindow({
      ...plan,
      distance: 3,
      stints: [plan.stints[0], { start: 2, compound: 'H' }, { start: 3, compound: 'M' }],
    }).choices.length,
    1,
  );
  assert.throws(() => pitWindow(plan, -1));
});
test('same stop preserves initial gap, impossible offsets do not wrap', () => {
  assert.equal(stopDuel(plan, 0, 2).delta, 2);
  assert.equal(stopDuel(plan, -6, 1), null);
  assert.equal(stopDuel(plan, 2, 1).lap, 8);
});
test('population statistics exclude unknown ranks, grid zero, and unrecognized statuses', () => {
  const rows = [
    { finish_position: 1, grid_position: 2, status: 'Finished' },
    { finish_position: 3, grid_position: 0, status: 'Engine' },
    { status: 'Unknown' },
  ];
  const r = report(rows);
  assert.equal(r.spread, 1);
  assert.equal(r.gain, 1);
  assert.equal(r.dnf, 50);
  assert.equal(report([]).win, null);
  assert.equal(report([]).dnf, null);
  assert.deepEqual(distribution(rows), [2, 0, 0, 0, 1]);
  assert.equal(
    correlation([
      [1, 2],
      [2, 1],
    ]),
    -1,
  );
  assert.equal(
    correlation([
      [2, 1],
      [2, 2],
    ]),
    null,
  );
});
test('best pace is relative to field fastest and CSV quotes formula text', () => {
  const data = entries([
    {
      event: { event_name: '=1+2' },
      results: [{ driver_code: 'AAA' }],
      analytics: {
        fastest_laps: [
          { driver_code: 'AAA', lap_time_ms: 1100 },
          { driver_code: 'BBB', lap_time_ms: 1000 },
        ],
      },
    },
  ]);
  assert.ok(Math.abs(data[0].pace - 10) < 1e-8);
  assert.ok(exportRows(data).includes("'=1+2"));
});
const speed = (v, ts = [0, 1, 2, 3, 4]) => ({ samples: ts.map((t) => ({ speed: v, t })) });
test('distance integral and time difference use shared start without extrapolation', () => {
  const r = distanceReview([speed(72), speed(108)]);
  assert.equal(r.limit, 80);
  assert.equal(r.points.at(-1).speed, 36);
  assert.ok(Math.abs(r.points.at(-1).delta + 4 / 3) < 1e-8);
  assert.equal(distanceReview([speed(72), speed(72, [0, 1, 3, 4])]), null);
  assert.equal(distanceReview([speed(72), speed(0)]), null);
  assert.equal(distanceReview([speed(90), speed(90, [0.5, 1, 2, 3, 4])]).start, 0.5);
});
test('stint trends require explicit pit flags, one compound and four timed laps', () => {
  const rows = [1, 2, 3, 4].map((lap_number) => ({
    lap_number,
    driver_code: 'AAA',
    compound: 'HARD',
    stint_number: 1,
    pit_in: false,
    pit_out: false,
    lap_time_ms: 80000 + lap_number * 100,
  }));
  assert.equal(stintTrend(rows, 'AAA', 2).slope, 0.1);
  rows[0].pit_in = null;
  assert.equal(stintTrend(rows, 'AAA', 2), null);
});
test('bend calculations use geometric chords and omit endpoints', () => {
  const result = pathInsights(
    [
      { x: 0, y: 0 },
      { x: 1, y: 0 },
      { x: 1, y: 2 },
    ],
    1,
  );
  assert.equal(result[0].turn, null);
  assert.equal(result[1].turn, 90);
  assert.equal(result[2].distance, 3);
});
test('replay retains only recorded tire life and consecutive rank changes', () => {
  const rows = buildTiming([
    { driver_code: 'AAA', lap_number: 1, position: 6, lap_time_ms: 80000 },
    { driver_code: 'AAA', lap_number: 2, position: 4, tire_life: 5, lap_time_ms: 81000 },
  ]).get('AAA');
  assert.equal(rows[0].age, null);
  assert.equal(rows[1].age, 5);
  assert.equal(rows[1].change, 2);
});
