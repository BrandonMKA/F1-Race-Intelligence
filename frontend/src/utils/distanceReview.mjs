// Interpolate speed at the first common elapsed instant and integrate a
// contiguous run. A missing speed, stop or dropout terminates the estimate.
function integrate(samples, start) {
  const i = samples.findIndex((s) => s.t >= start);
  if (i < 0) return [];
  const out = [];
  const b = samples[i];
  if (b.t > start) {
    const a = samples[i - 1];
    if (!a || b.t - a.t > 1 || !(a.speed > 0 && b.speed > 0)) return [];
    out.push({ t: start, speed: a.speed + ((b.speed - a.speed) * (start - a.t)) / (b.t - a.t), m: 0 });
  }
  for (const s of samples.slice(i)) {
    const prev = out.at(-1);
    if (!Number.isFinite(s.speed) || s.speed <= 0 || (prev && (s.t - prev.t > 1 || s.t <= prev.t)))
      break;
    const m = prev ? prev.m + ((s.t - prev.t) * (s.speed + prev.speed)) / 7.2 : 0;
    out.push({ t: s.t, speed: s.speed, m });
  }
  return out;
}

function atDistance(path, m) {
  if (m === 0) return path[0];
  const j = path.findIndex((s) => s.m >= m);
  const a = path[j - 1],
    b = path[j];
  const f = (m - a.m) / (b.m - a.m);
  return { t: a.t + (b.t - a.t) * f, speed: a.speed + (b.speed - a.speed) * f };
}

export function distanceReview(traces) {
  if (traces.length !== 2 || traces.some((t) => !t.samples.length)) return null;
  const start = Math.max(...traces.map((t) => t.samples[0].t));
  if (start > 1) return null;
  const paths = traces.map((t) => integrate(t.samples, start));
  const limit = Math.min(...paths.map((p) => p.at(-1)?.m ?? 0));
  if (limit < 50) return null;
  const points = Array.from({ length: 201 }, (_, i) => {
    const m = limit * (i / 200);
    const [a, b] = paths.map((path) => atDistance(path, m));
    return { m, a, b, delta: b.t - a.t, speed: b.speed - a.speed };
  });
  return { start, points, limit };
}

export function stintTrend(laps, driver, lap) {
  const rows = laps.filter((r) => r.driver_code === driver);
  const ref = rows.find((r) => r.lap_number === lap);
  if (!ref?.compound || ref.stint_number == null) return null;
  const clean = rows
    .filter(
      (r) =>
        r.stint_number === ref.stint_number &&
        r.compound === ref.compound &&
        r.pit_in === false &&
        r.pit_out === false &&
        r.lap_time_ms > 0,
    )
    .sort((a, b) => a.lap_number - b.lap_number);
  if (clean.length < 4) return null;
  const mean = (xs) => xs.reduce((a, b) => a + b, 0) / xs.length;
  const x = mean(clean.map((r) => r.lap_number)),
    y = mean(clean.map((r) => r.lap_time_ms));
  const variance = mean(clean.map((r) => (r.lap_number - x) ** 2));
  if (!variance) return null;
  return {
    compound: ref.compound,
    count: clean.length,
    mean: y,
    rows: clean,
    spread: Math.sqrt(mean(clean.map((r) => (r.lap_time_ms - y) ** 2))) / 1000,
    slope: mean(clean.map((r) => (r.lap_number - x) * (r.lap_time_ms - y))) / variance / 1000,
  };
}
