import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { discoverRaces, archiveCoverage } from '../utils/raceDiscovery.mjs';
import './raceDiscovery.css';
export default function RaceDiscovery({events=[]}) {
  const [query,setQuery]=useState(''), [year,setYear]=useState('all');
  const [coverage,setCoverage]=useState('all'), [limit,setLimit]=useState(12);
  const years=useMemo(()=>[...new Set(events.map(e=>Number(e.season)))].sort((a,b)=>b-a),[events]);
  const matches=useMemo(()=>discoverRaces(events,query,year,coverage),[events,query,year,coverage]);
  const stats=archiveCoverage(events);
  return <section className="discovery" aria-labelledby="discovery-heading">
    <header className="discovery-head"><div><span className="command-label">Race archive</span><h2 id="discovery-heading">Find a race</h2><p>Search by race name, season or round.</p></div><Link className="discovery-operations" to="/operations">Data coverage ↗</Link></header>
    <div className="discovery-coverage" role="group" aria-label="Archive timing coverage"><div><strong>{stats.timing}</strong><span>Races with lap records</span></div><div><strong>{stats.resultsOnly}</strong><span>Results only</span></div><div><strong>{stats.unknown}</strong><span>Unknown coverage</span></div></div>
    <div className="discovery-controls"><label>Search races<input type="search" value={query} placeholder="Monaco, 2024, round 5…" onChange={e=>{setQuery(e.target.value);setLimit(12)}}/></label><label>Season<select value={year} onChange={e=>{setYear(e.target.value);setLimit(12)}}><option value="all">All seasons</option>{years.map(y=><option key={y} value={y}>{y}</option>)}</select></label><label>Coverage<select value={coverage} onChange={e=>{setCoverage(e.target.value);setLimit(12)}}><option value="all">All races</option><option value="timing">With lap records</option><option value="results">Results only</option></select></label></div>
    <p className="discovery-count" role="status">{matches.length} matching races · Lap coverage does not guarantee telemetry or replay availability.</p>
    <div className="discovery-grid">{matches.slice(0,limit).map(e=><Link className="discovery-race" key={e.event_id} to={`/seasons/${e.season}/races/${e.event_id}`}><div className="discovery-race-top"><span>{e.season} / R{String(e.round_number).padStart(2,'0')}</span><span aria-hidden="true">↗</span></div><h3>{e.event_name}</h3><div className="discovery-race-bottom"><span className={Number(e.lap_count)>0?'discovery-dot ready':'discovery-dot'}/>{Number(e.lap_count)>0?`${Number(e.lap_count).toLocaleString()} lap records`:e.lap_count===0?'Results only':'Coverage unknown'}</div></Link>)}</div>
    {!matches.length&&<p>No matching races. Change your filters to explore the archive.</p>}
    {matches.length>limit&&<button className="discovery-more" type="button" onClick={()=>setLimit(n=>n+12)}>Show more races ({matches.length-limit} remaining)</button>}
  </section>;
}
