const positive = n => Number.isFinite(n) && n > 0;
export const median = values => {
  const sorted = values.filter(positive).sort((a,b)=>a-b);
  const i = Math.floor(sorted.length/2);
  return sorted.length ? (sorted[i]+sorted[Math.floor((sorted.length-1)/2)])/2 : null;
};
export function raceMetrics(laps, results) {
  const groups = new Map(results.map(r=>[r.driver_code, []]));
  for (const lap of laps) groups.get(lap.driver_code)?.push(lap);
  return results.map(r=>{
    const rows = groups.get(r.driver_code).slice().sort((a,b)=>a.lap_number-b.lap_number);
    const timed = rows.filter(l=>positive(l.lap_time_ms));
    const clean = timed.filter(l=>l.pit_in===false && l.pit_out===false);
    const sectors = [1,2,3].map(i=>{
      const v=rows.map(l=>l[`sector_${i}_ms`]).filter(positive);
      return v.length ? Math.min(...v) : null;
    });
    return {...r, rows, timed:timed.length, clean:clean.length, median:median(clean.map(l=>l.lap_time_ms)),
      fastest:timed.length?Math.min(...timed.map(l=>l.lap_time_ms)):null, sectors,
      pitIn:rows.filter(l=>l.pit_in===true).length,
      pitKnown:rows.filter(l=>typeof l.pit_in==='boolean').length,
      gain:positive(r.grid_position)&&positive(r.finish_position)?r.grid_position-r.finish_position:null};
  });
}
export function series(rows, field, from, to) {
  const byLap = new Map(rows.filter(l=>positive(l[field])).map(l=>[l.lap_number,l[field]]));
  return Array.from({length:Math.max(0,to-from+1)},(_,i)=>({lap:from+i,value:byLap.get(from+i)??null}));
}
export function segments(points) {
  const out=[]; let part=[];
  for(const p of points){if(p.value===null){if(part.length)out.push(part);part=[];}else part.push(p);}
  if(part.length)out.push(part);
  return out;
}
export const clock = ms => positive(ms)?`${Math.floor(ms/60000)}:${((ms%60000)/1000).toFixed(3).padStart(6,'0')}`:'—';
