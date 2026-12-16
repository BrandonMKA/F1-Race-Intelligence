// Observed per-driver lap records, not a synchronized race clock.
export function buildReplay(results, laps) {
  const drivers = [...new Set(results.map(r => r.driver_code).filter(Boolean))];
  const allowed = new Set(drivers);
  const records = new Map();
  let last = 0;
  for (const r of laps) {
    if (!allowed.has(r.driver_code) || !Number.isInteger(r.lap_number) || r.lap_number < 1 || r.lap_number > 300) continue;
    const key = `${r.lap_number}:${r.driver_code}`;
    if (records.has(key)) throw new Error(`Duplicate replay record: ${key}`);
    records.set(key, r);
    last = Math.max(last, r.lap_number);
  }
  const frames = Array.from({length:last}, (_,i) => {
    const lap = i+1;
    const rows = drivers.map(code => {
      const row = records.get(`${lap}:${code}`);
      const previous = records.get(`${lap-1}:${code}`);
      const valid = p => Number.isInteger(p) && p > 0 && p <= 100;
      const position = valid(row?.position) ? row.position : null;
      const gain = position !== null && valid(previous?.position) ? previous.position-position : null;
      return {code, position, gain, recorded: Boolean(row), compound:row?.compound ?? null, time: Number.isFinite(row?.lap_time_ms) && row.lap_time_ms > 0 ? row.lap_time_ms : null};
    }).sort((a,b) => (a.position ?? Infinity)-(b.position ?? Infinity) || a.code.localeCompare(b.code));
    return {lap, rows, known: rows.filter(r=>r.position!==null).length};
  });
  return {drivers, frames, last};
}
export function stepLap(lap,last,delta=1) {
  return Math.max(1,Math.min(Math.max(1,last),lap+delta));
}
