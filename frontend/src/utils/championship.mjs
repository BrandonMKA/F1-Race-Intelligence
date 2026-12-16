// Archived race points only. Never fill missing rounds or apply official rules.
export function championshipArchive(summaries, season) {
  const seen = new Set();
  const races = [...summaries].sort((a,b)=>a.event.round_number-b.event.round_number);
  const drivers = new Map(), teams = new Map(), frames = [];
  const add = (map,key,name,points) => {
    const current = map.get(key) ?? {key,name,points:0};
    current.points += points;
    map.set(key,current);
  };
  for (const race of races) {
    const {event,results}=race;
    const round=Number(event.round_number);
    if(Number(event.season)!==Number(season)||!Number.isInteger(round)||round<1||round>100||seen.has(round)||!Array.isArray(results)||!results.length||results.length!==Number(event.result_count)) throw new Error('Invalid or duplicate archive round');
    seen.add(round);
    const codes=new Set();
    for (const r of results) {
      if(!r.driver_code||codes.has(r.driver_code)||!r.constructor_name||!Number.isFinite(r.points)) throw new Error(`Incomplete or duplicate classification in round ${round}`);
      codes.add(r.driver_code);
      add(drivers,r.driver_code,r.full_name||r.driver_code,r.points);
      add(teams,r.constructor_name,r.constructor_name,r.points);
    }
    frames.push({round,drivers:Object.fromEntries([...drivers].map(([k,v])=>[k,v.points])),teams:Object.fromEntries([...teams].map(([k,v])=>[k,v.points]))});
  }
  const lastRound=frames.at(-1)?.round??0;
  const missing=Array.from({length:lastRound},(_,i)=>i+1).filter(r=>!seen.has(r));
  const order=(a,b)=>b.points-a.points||a.name.localeCompare(b.name);
  return {frames,lastRound,missing,drivers:[...drivers.values()].sort(order),teams:[...teams.values()].sort(order)};
}

export function projectPoints(a,b,rounds,awardA,awardB) {
  if(![a,b,awardA,awardB].every(Number.isFinite)||!Number.isInteger(rounds)||rounds<0||rounds>24||awardA<0||awardA>100||awardB<0||awardB>100) throw new Error('Invalid scenario parameters');
  const steps=Array.from({length:rounds+1},(_,i)=>({round:i,a:a+i*awardA,b:b+i*awardB}));
  const end=steps.at(-1);
  return {steps,end,delta:end.a-end.b};
}

export function archiveSeries(archive,mode,key) {
  // Null breaks the chart at an unarchived round. Later totals remain archive-only.
  const frames=new Map(archive.frames.map(f=>[f.round,f]));
  return Array.from({length:archive.lastRound},(_,i)=>({round:i+1,points:frames.get(i+1)?.[mode]?.[key]??null}));
}
