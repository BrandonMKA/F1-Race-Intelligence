// Events are lap observations, never official race-control timestamps.
export function buildEvents(timing,laps){
  const records=new Map();
  for(const r of laps){const key=`${r.driver_code}:${r.lap_number}`;records.set(key,records.has(key)?null:r);}
  const events=[];
  for(const [code,rows] of timing){
    for(let i=0;i<rows.length;i++){
      const r=rows[i],prev=rows[i-1],raw=records.get(`${code}:${r.lap}`);
      const add=(kind,label)=>events.push({id:`${code}:${r.lap}:${kind}`,code,lap:r.lap,time:r.elapsed,kind,label});
      if(raw?.pit_in===true)add('pit-in','Pit entry recorded');
      if(raw?.pit_out===true)add('pit-out','Pit exit recorded');
      if(prev?.compound&&r.compound&&prev.compound!==r.compound)add('tire',`${prev.compound} → ${r.compound}`);
      if(Number.isInteger(prev?.position)&&Number.isInteger(r.position)&&prev.position!==r.position){
        const delta=prev.position-r.position;
        add('position',`${delta>0?'+':''}${delta} places · P${prev.position} → P${r.position}`);
      }
    }
  }
  return events.sort((a,b)=>a.time-b.time||a.id.localeCompare(b.id));
}
export function eventsAt(events,time,limit=6){
  let lo=0,hi=events.length;
  while(lo<hi){const mid=(lo+hi)>>>1;if(events[mid].time<=time)lo=mid+1;else hi=mid;}
  return events.slice(Math.max(0,lo-limit),lo).reverse();
}
