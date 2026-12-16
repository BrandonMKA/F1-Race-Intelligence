export const raceOrder = (a,b) => Number(a.season)-Number(b.season) || Number(a.round_number)-Number(b.round_number);
export const seasonList = events => [...new Set(events.map(e=>Number(e.season)).filter(Number.isFinite))].sort((a,b)=>b-a);
export function archiveTotals(races) {
  const drivers = new Map(), teams = new Map();
  for (const race of races) for (const r of race.results) {
    const key = r.driver_code;
    if (!key) continue;
    const d = drivers.get(key) || {name:r.full_name || key, code:key, points:0, starts:0, wins:0};
    d.starts++; if (Number.isFinite(r.points)) d.points+=r.points;
    if (r.finish_position===1) d.wins++;
    drivers.set(key,d);
    if (r.constructor_name) { const t=teams.get(r.constructor_name)||{name:r.constructor_name,points:0,wins:0}; if(Number.isFinite(r.points))t.points+=r.points; if(r.finish_position===1)t.wins++; teams.set(t.name,t); }
  }
  const order=(a,b)=>b.points-a.points||b.wins-a.wins||a.name.localeCompare(b.name);
  return {drivers:[...drivers.values()].sort(order),teams:[...teams.values()].sort(order)};
}
