export function nearestSample(samples, cursor, tolerance = .5) {
  if (!Number.isFinite(cursor)) return null;
  let best = null;
  for (const p of samples) {
    if (Number.isFinite(p.t) && (!best || Math.abs(p.t-cursor)<Math.abs(best.t-cursor))) best=p;
  }
  return best && Math.abs(best.t-cursor)<=tolerance ? best : null;
}
export function stintAt(rows, lap) {
  const row=rows.find(r=>r.lap===lap);
  if (!row) return null;
  const next=rows.find(r=>r.lap>lap && r.pit);
  return { ...row, remaining: next ? next.lap-lap-1 : rows.at(-1).lap-lap };
}
