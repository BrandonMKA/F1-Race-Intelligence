// Names are conservative archive identities, not authoritative global driver IDs.
export const identity = r => (r.full_name || [r.first_name,r.last_name].filter(Boolean).join(' ')).trim().normalize('NFC').toLowerCase();
export function profiles(summaries) {
 const map=new Map(), seen=new Set();
 for(const s of summaries) {
  const e=s.event; if(!e?.event_id || seen.has(e.event_id)) continue; seen.add(e.event_id);
  for(const r of s.results) {
   const id=identity(r); if(!id) continue;
   const d=map.get(id)||{id,name:r.full_name||`${r.first_name||''} ${r.last_name||''}`.trim(),rows:[]};
   if(d.rows.some(x=>x.event_id===e.event_id)) continue;
   d.rows.push({...r,event_id:e.event_id,season:e.season,round_number:e.round_number,event_name:e.event_name}); map.set(id,d);
  }
 }
 return [...map.values()].map(d=>({...d,rows:d.rows.sort((a,b)=>b.season-a.season||b.round_number-a.round_number),...metrics(d.rows)})).sort((a,b)=>b.wins-a.wins||b.entries-a.entries||a.name.localeCompare(b.name));
}
export function metrics(rows){
 const points=rows.filter(r=>Number.isFinite(r.points));
 return {entries:rows.length,wins:rows.filter(r=>r.finish_position===1).length,podiums:rows.filter(r=>Number.isInteger(r.finish_position)&&r.finish_position>=1&&r.finish_position<=3).length,points:points.length?points.reduce((s,r)=>s+r.points,0):null,pointsKnown:points.length};
}
