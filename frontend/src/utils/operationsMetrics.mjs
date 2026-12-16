export const fields = ['lap_time_ms','position','compound','stint_number','sector_1_ms','sector_2_ms','sector_3_ms','pit_in','pit_out'];
export function archiveHealth(events, manifest) {
  if (!Array.isArray(events) || manifest?.race_count !== events.length || !manifest.files) throw new Error('Invalid archive index');
  const seasons = new Map(), sources = new Map(), counts = Object.fromEntries(fields.map(f=>[f,0]));
  let laps=0, results=0, timing=0, bytes=0;
  for (const file of Object.values(manifest.files)) {
    if (!Number.isSafeInteger(file.bytes) || file.bytes<0) throw new Error('Invalid file size');
    bytes+=file.bytes;
  }
  const ids = new Set();
  for (const e of events) {
    if (ids.has(e.event_id) || !Number.isSafeInteger(e.lap_count) || e.lap_count<0 || !Number.isSafeInteger(e.result_count) || e.result_count<1) throw new Error('Invalid event counts');
    ids.add(e.event_id); laps+=e.lap_count; results+=e.result_count; timing+=Number(e.lap_count>0);
    const s=seasons.get(e.season) ?? {season:e.season,races:0,timing:0,rounds:[]};
    s.races++; s.timing+=Number(e.lap_count>0); s.rounds.push(e.round_number); seasons.set(e.season,s);
    const source=e.source || 'Unknown'; sources.set(source,(sources.get(source)??0)+1);
    for (const f of fields) {
      const n=e.coverage?.[f];
      if (!Number.isSafeInteger(n)||n<0||n>e.lap_count) throw new Error('Invalid measurement coverage');
      counts[f]+=n;
    }
  }
  return {races:events.length,timing,results,laps,bytes,counts,seasons:[...seasons.values()].sort((a,b)=>b.season-a.season).map(s=>({...s,gaps:Array.from({length:Math.max(...s.rounds)},(_,i)=>i+1).filter(r=>!s.rounds.includes(r))})),sources:[...sources.entries()].sort((a,b)=>b[1]-a[1]),budget:bytes>=500e6?'At or above cutoff':bytes>=350e6?'Warning':bytes>250e6?'Above target':'Within target'};
}
