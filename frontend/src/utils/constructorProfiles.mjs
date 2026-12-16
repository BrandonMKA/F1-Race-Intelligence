export function teamMetrics(rows) {
 const known=rows.filter(r=>Number.isFinite(r.points));
 return {races:new Set(rows.map(r=>r.event_id)).size,entries:rows.length,wins:rows.filter(r=>r.finish_position===1).length,podiums:rows.filter(r=>Number.isInteger(r.finish_position)&&r.finish_position>=1&&r.finish_position<=3).length,points:known.length?known.reduce((a,r)=>a+r.points,0):null,known:known.length};
}
export function teams(summaries){
 const map=new Map(),seen=new Set();
 for(const s of summaries){const e=s.event;if(!e?.event_id||seen.has(e.event_id))continue;seen.add(e.event_id);
  for(const r of s.results){const name=r.constructor_name?.trim();if(!name)continue;const id=name.normalize('NFC').toLowerCase();const team=map.get(id)||{id,name,rows:[]};team.rows.push({...r,event_id:e.event_id,event_name:e.event_name,season:e.season,round_number:e.round_number});map.set(id,team);}}
 return [...map.values()].map(t=>({...t,rows:t.rows.sort((a,b)=>b.season-a.season||b.round_number-a.round_number),...teamMetrics(t.rows)})).sort((a,b)=>b.wins-a.wins||a.name.localeCompare(b.name));
}
export function lineups(rows){const map=new Map();for(const r of rows){const name=(r.full_name||[r.first_name,r.last_name].filter(Boolean).join(' ')).trim();if(!name)continue;const id=name.normalize('NFC').toLowerCase();const d=map.get(id)||{name,rows:[]};d.rows.push(r);map.set(id,d);}return [...map.values()].map(d=>({...d,...teamMetrics(d.rows)})).sort((a,b)=>b.wins-a.wins||b.entries-a.entries||a.name.localeCompare(b.name));}
export function headToHead(a,b){const other=new Map(b.map(r=>[r.event_id,r]));let wins=0,losses=0,ties=0;for(const r of a){const q=other.get(r.event_id);if(!Number.isInteger(r.finish_position)||r.finish_position<1||!Number.isInteger(q?.finish_position)||q.finish_position<1)continue;if(r.finish_position<q.finish_position)wins++;else if(r.finish_position>q.finish_position)losses++;else ties++;}return {wins,losses,ties};}
