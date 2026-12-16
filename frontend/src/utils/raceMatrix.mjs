import { median } from './raceMetrics.mjs';
import { tireBreakdown } from './fieldReview.mjs';

export function raceMatrix(metrics, strict = true) {
  const rows = [...metrics].sort(
    (a, b) => (a.finish_position || Infinity) - (b.finish_position || Infinity),
  );
  const times = new Map();
  let count = 0,
    best = null;
  const drivers = rows.map((driver, index) => {
    const cells = new Map();
    for (const sample of driver.rows) {
      const lap = sample.lap_number;
      if (!Number.isInteger(lap) || lap < 1) continue;
      count = Math.max(count, lap);
      cells.set(lap, cells.has(lap) ? null : sample);
    }
    for (const [lap, sample] of cells) {
      const ms = sample?.lap_time_ms;
      if (!Number.isFinite(ms) || ms <= 0) continue;
      if (!best || ms < best.ms) best = { index, lap, ms };
      if (strict && (sample.pit_in !== false || sample.pit_out !== false)) continue;
      if (!times.has(lap)) times.set(lap, []);
      times.get(lap).push(ms);
    }
    return { ...driver, cells };
  });
  const reference = new Map(
    [...times].filter(([, values]) => values.length >= 3).map(([lap, values]) => [lap, median(values)]),
  );
  const tires = tireBreakdown(drivers.flatMap((d) => [...d.cells.values()].filter(Boolean)));
  return { strict, drivers, count, reference, tires, best };
}
export function paceBand(sample, reference, strict = true) {
  if (!sample) return 'missing';
  if (sample.pit_in || sample.pit_out) return 'pit';
  if (
    !reference ||
    (strict && (sample.pit_in !== false || sample.pit_out !== false)) ||
    !Number.isFinite(sample.lap_time_ms) ||
    sample.lap_time_ms <= 0
  )
    return 'unknown';
  const delta = sample.lap_time_ms - reference;
  return delta <= -1000
    ? 'quick'
    : delta < -250
      ? 'fast'
      : delta <= 250
        ? 'even'
        : delta < 1000
          ? 'slow'
          : 'late';
}
