// Reconstruct only consecutive, timed laps. No invented timestamps after gaps.
export function buildTiming(laps) {
  const drivers = new Map();
  for (const row of laps) {
    const code = row.driver_code,
      lap = row.lap_number;
    if (!code || !Number.isInteger(lap) || lap < 1 || lap > 300) continue;
    if (!drivers.has(code)) drivers.set(code, new Map());
    const records = drivers.get(code);
    if (records.has(lap)) {
      records.set(lap, null);
      continue;
    }
    records.set(lap, row);
  }
  const timelines = new Map();
  for (const [code, records] of drivers) {
    const timeline = [];
    let elapsed = 0;
    for (let lap = 1; lap <= 300; lap++) {
      const row = records.get(lap),
        duration = row?.lap_time_ms;
      if (!Number.isFinite(duration) || duration <= 0) break;
      elapsed += duration / 1000;
      const position =
        Number.isInteger(row.position) && row.position > 0 && row.position <= 100 ? row.position : null;
      const previous = timeline.at(-1)?.position;
      timeline.push({
        lap,
        elapsed,
        position,
        duration,
        compound: row.compound ?? null,
        change: position && previous ? previous - position : null,
        age: Number.isInteger(row.tire_life) && row.tire_life >= 0 ? row.tire_life : null,
        sectors: [row.sector_1_ms, row.sector_2_ms, row.sector_3_ms],
      });
    }
    timelines.set(code, timeline);
  }
  return timelines;
}
export function timingAt(timeline, time) {
  if (!timeline?.length || !Number.isFinite(time) || time < 0) return null;
  let lo = 0,
    hi = timeline.length;
  while (lo < hi) {
    const mid = (lo + hi) >>> 1;
    if (timeline[mid].elapsed <= time) lo = mid + 1;
    else hi = mid;
  }
  return lo ? timeline[lo - 1] : null;
}
export function timingOrder(a, b) {
  // Archived lap rank, not instantaneous race order; never invent gaps or tie breaks.
  return (
    (a.timing?.position ?? Infinity) - (b.timing?.position ?? Infinity) || a.code.localeCompare(b.code)
  );
}
export function formatLap(ms) {
  if (!Number.isFinite(ms) || ms <= 0) return '—';
  const value = Math.round(ms);
  return `${Math.floor(value / 60000)}:${String(Math.floor((value % 60000) / 1000)).padStart(2, '0')}.${String(value % 1000).padStart(3, '0')}`;
}
