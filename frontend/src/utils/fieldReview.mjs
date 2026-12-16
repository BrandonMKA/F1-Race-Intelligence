const rank = value => Number.isInteger(value) && value > 0;

export function roundResults(history) {
  const rounds = new Map(history.map(({event, results}) => [event.round_number, {
    event, drivers:new Map(results.map(r=>[r.driver_code,r]))
  }]));
  const last = Math.max(0,...[...rounds.keys()].filter(n=>rank(n)&&n<=100));
  return Array.from({length:last},(_,i)=>rounds.get(i+1)??null);
}

export function gridChanges(results) {
  return results.filter(r=>rank(r.grid_position)&&rank(r.finish_position))
    .map(r=>({...r,change:r.grid_position-r.finish_position}))
    .sort((a,b)=>b.change-a.change||a.finish_position-b.finish_position);
}

export function positionLabel(position) {
  return rank(position)?`P${position}`:'—';
}

export const compoundColors = {
  SOFT:'#ff5963', MEDIUM:'#e8b54a', HARD:'#b9c3d0', INTERMEDIATE:'#42b984', WET:'#49a8ff',
  SUPERSOFT:'#fc8337', ULTRASOFT:'#a978e7', HYPERSOFT:'#f58bd4', SUPERHARD:'#6194c9',
  UNKNOWN:'#667080'
};

export function tireBreakdown(rows) {
  const counts=new Map();
  for (const row of rows) {
    const raw=String(row.compound??'').trim().toUpperCase();
    const key=Object.hasOwn(compoundColors,raw)?raw:'UNKNOWN';
    counts.set(key,(counts.get(key)??0)+1);
  }
  let offset=0;
  return [...counts].map(([name,count])=>{
    const start=offset;
    const length=100*count/rows.length;
    offset+=length;
    return {name,count,start,length,color:compoundColors[name]};
  });
}
