import { identity } from './driverProfiles.mjs';
import { outcome } from './replayContinuity.mjs';
const valid = (n) => Number.isInteger(n) && n > 0;
export const mean = (arr) => (arr.length ? arr.reduce((a, b) => a + b, 0) / arr.length : null);
function sd(arr) {
  const m = mean(arr);
  return arr.length > 1 ? Math.sqrt(mean(arr.map((x) => (x - m) ** 2))) : null;
}
export const fmt = (n) => (Number.isFinite(n) ? Number(n.toFixed(2)).toLocaleString() : '—');
export function correlation(pairs) {
  const values = pairs.filter((p) => p.every(Number.isFinite));
  const x = values.map((p) => p[0]),
    y = values.map((p) => p[1]);
  const sx = sd(x),
    sy = sd(y),
    mx = mean(x),
    my = mean(y);
  return sx && sy ? mean(values.map(([a, b]) => (a - mx) * (b - my))) / (sx * sy) : null;
}
export function group(rows, key) {
  const groups = new Map();
  for (const row of rows) {
    const k = key(row);
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(row);
  }
  return groups;
}
export function report(rows) {
  const ranked = rows.filter((r) => valid(r.finish_position));
  const gains = ranked
    .filter((r) => valid(r.grid_position))
    .map((r) => r.grid_position - r.finish_position);
  const positions = ranked.map((r) => r.finish_position);
  const points = rows.map((r) => r.points).filter(Number.isFinite);
  const times = rows.map((r) => r.best).filter((n) => Number.isFinite(n) && n > 0);
  const kinds = rows.map((r) => outcome(r.status).kind);
  const dnfs = kinds.filter((k) => k === 'dnf').length;
  const known =
    dnfs + rows.filter((r, i) => kinds[i] === 'finished' || /^lapped$/i.test(r.status)).length;
  return {
    entries: rows.length,
    ranked: ranked.length,
    finish: mean(positions),
    spread: sd(positions),
    gain: mean(gains),
    paired: gains.length,
    points: mean(points),
    win: positions.length ? 100 * mean(positions.map((p) => +(p === 1))) : null,
    podium: positions.length ? 100 * mean(positions.map((p) => +(p <= 3))) : null,
    dnf: known ? (100 * dnfs) / known : null,
    known,
    best: times.length ? Math.min(...times) / 1000 : null,
    pace: mean(rows.map((r) => r.pace).filter(Number.isFinite)),
  };
}
export const measures = {
  finish: 'Mean finish',
  gain: 'Mean grid gain',
  points: 'Points / known entry',
  spread: 'Finish deviation',
  win: 'Wins %',
  podium: 'Podiums %',
  dnf: 'Recognized DNF %',
  pace: 'Best lap gap %',
};
export function entries(summaries) {
  return summaries.flatMap(({ event, results, analytics }) => {
    const times = new Map(
      (analytics?.fastest_laps ?? [])
        .filter((l) => valid(l.lap_time_ms))
        .map((l) => [l.driver_code, l.lap_time_ms]),
    );
    const fastest = Math.min(...times.values());
    return results.map((r) => ({
      ...r,
      driver: identity(r),
      team: r.constructor_name?.trim().normalize('NFC').toLowerCase(),
      event_id: event.event_id,
      event_name: event.event_name,
      season: event.season,
      round_number: event.round_number,
      best: times.get(r.driver_code),
      pace: times.has(r.driver_code) ? 100 * (times.get(r.driver_code) / fastest - 1) : null,
    }));
  });
}
export function distribution(rows) {
  const counts = [0, 0, 0, 0, 0];
  for (const r of rows) {
    const p = r.finish_position;
    counts[!valid(p) ? 4 : p <= 3 ? 0 : p <= 10 ? 1 : p <= 15 ? 2 : 3]++;
  }
  return counts;
}
export function exportRows(rows) {
  const columns = [
    'season',
    'round_number',
    'event_name',
    'driver_code',
    'constructor_name',
    'grid_position',
    'finish_position',
    'points',
    'status',
    'best',
    'pace',
  ];
  const escape = (v) => {
    const raw = String(v ?? '');
    const safe = typeof v === 'string' && /^\s*[=+@-]/.test(raw) ? "'" + raw : raw;
    return '"' + safe.replaceAll('"', '""') + '"';
  };
  return [columns.join(','), ...rows.map((r) => columns.map((c) => escape(r[c])).join(','))].join(
    '\r\n',
  );
}
