export function discoverRaces(events, query='', year='all', coverage='all') {
  const words = query.toLowerCase().trim().split(/\s+/).filter(Boolean);
  return events.filter(e => {
    const text = `${e.event_name ?? ''} ${e.season} round ${e.round_number} r${e.round_number} ${e.event_id}`.toLowerCase();
    return (year === 'all' || String(e.season) === String(year)) &&
      (coverage === 'all' || (coverage === 'timing' ? Number(e.lap_count)>0 : e.lap_count===0)) &&
      words.every(word => text.includes(word));
  }).sort((a,b)=>Number(b.season)-Number(a.season)||Number(b.round_number)-Number(a.round_number));
}
export function archiveCoverage(events) {
  const timing = events.filter(e=>Number(e.lap_count)>0).length;
  const resultsOnly = events.filter(e=>e.lap_count === 0).length;
  return {total:events.length,timing,resultsOnly,unknown:events.length-timing-resultsOnly};
}
