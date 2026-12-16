// Convert the versioned publication contract into the existing dashboard contract.
export function adaptRace(summary, laps) {
  const { event, results, analytics } = summary;
  if (!Array.isArray(results) || !Array.isArray(laps) || !analytics || !event ||
      results.length !== event.result_count || laps.length !== event.lap_count) {
    throw new Error('Race partition has invalid row counts or structure.');
  }
  const sorted = results.map(r => ({ ...r, driver_id: r.driver_code }))
    .sort((a,b) => (a.finish_position ?? Infinity) - (b.finish_position ?? Infinity));
  const byCode = new Map(sorted.map(r => [r.driver_code, r]));
  const decorate = row => ({ ...row, driver_id: row.driver_code,
    constructor_name: byCode.get(row.driver_code)?.constructor_name ?? null });
  const teams = analytics.constructors.map(team => {
    const members = sorted.filter(r => r.constructor_name === team.constructor_name);
    const positions = members.map(r => r.finish_position).filter(Number.isFinite);
    return { ...team, constructor_id: team.constructor_name, total_points: team.points,
      driver_count: members.length, best_finish: positions.length ? Math.min(...positions) : null,
      average_finish: positions.length ? positions.reduce((a,b)=>a+b,0)/positions.length : null };
  });
  const stints = analytics.stints.map(s => {
    const times = laps.filter(l => l.driver_code === s.driver_code && l.stint_number === s.stint_number && l.compound === s.compound)
      .map(l => l.lap_time_ms).filter(Number.isFinite);
    return { ...decorate(s), first_lap: s.start_lap, last_lap: s.end_lap, lap_count: s.observed_laps,
      average_lap_time_ms: times.length ? times.reduce((a,b)=>a+b,0)/times.length : null,
      fastest_lap_time_ms: times.length ? Math.min(...times) : null };
  });
  return { event, results: sorted, laps, constructors: teams, stints,
    fastestLaps: analytics.fastest_laps.slice(0,20).map((r,i)=>({...decorate(r),position:i+1})),
    positionGains: analytics.position_gains.map(decorate) };
}
