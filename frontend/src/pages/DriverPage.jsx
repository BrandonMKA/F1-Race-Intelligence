import ProfileReview from '../components/ProfileReview';
import {useEffect,useMemo,useState} from 'react';
import {Link,useParams} from 'react-router-dom';
import {getRaceSummary} from '../api/f1Api';
import {profiles,metrics} from '../utils/driverProfiles.mjs';
import './driverProfiles.css';
export default function DriverPage({events}) {
 const {driverId}=useParams();
 const [state,setState]=useState({rows:[],done:0,failed:0});
 const [query,setQuery]=useState('');
 const [year,setYear]=useState('all');
 useEffect(()=>{
  const ctrl=new AbortController(); let active=true;
  setState({rows:[],done:0,failed:0});
  async function load(){const rows=[];let failed=0;const ordered=[...events].sort((a,b)=>b.season-a.season||b.round_number-a.round_number);
   for(let i=0;i<ordered.length;i+=4){
    const batch=await Promise.allSettled(ordered.slice(i,i+4).map(e=>getRaceSummary(e.event_id,ctrl.signal)));
    if(!active)return;
    for(const item of batch){if(item.status==='fulfilled')rows.push(item.value);else failed++;}
    setState({rows:[...rows],done:Math.min(i+4,ordered.length),failed});
   }
  } load();return()=>{active=false;ctrl.abort();};
 },[events]);
 const people=useMemo(()=>profiles(state.rows),[state.rows]);
 const d=people.find(p=>p.id===driverId);
 const years=d?[...new Set(d.rows.map(r=>r.season))]:[];
 const rows=d?.rows.filter(r=>year==='all'||String(r.season)===year)||[];
 const m=metrics(rows);
 return <section className="driver-workspace"><header className="driver-intro"><small>RACE INTELLIGENCE / DRIVER INDEX</small><h1>{d?.name||(driverId?'Driver profile':'Drivers')}</h1><p>Career records within the available archive · Grand Prix results only</p><span role="status">{state.done}/{events.length} summaries scanned · {state.failed} unavailable</span><progress max={events.length||1} value={state.done}/></header>
 {driverId?<><Link to="/drivers">← All drivers</Link>{d?<><div className="driver-controls"><label>Season <select value={year} onChange={e=>setYear(e.target.value)}><option value="all">All archived seasons</option>{years.map(y=><option key={y}>{y}</option>)}</select></label><span>{[...new Set(rows.map(r=>r.constructor_name).filter(Boolean))].join(' / ')}</span></div><div className="driver-metrics">{[['Entries',m.entries],['Wins',m.wins],['Podiums',m.podiums],['Recorded points',m.points??'—']].map(([label,value])=><article key={label}><small>{label}</small><strong>{value}</strong></article>)}</div><p>Points available for {m.pointsKnown}/{m.entries} entries. Sprint points and championship adjustments are excluded.</p><ProfileReview rows={rows} profile={d} summaries={state.rows} /> <div className="driver-history"><h2>Season progression</h2>{years.filter(y=>year==='all'||String(y)===year).map(y=>{const stats=metrics(d.rows.filter(r=>r.season===y));return <div className="driver-season" key={y}><Link to={`/seasons/${y}`}>{y}</Link><div className="driver-bar"><span style={{width:`${stats.wins/Math.max(stats.entries,1)*100}%`}}/></div><span>{stats.wins}/{stats.entries} wins / entries</span></div>})}<h2>Race history</h2><div className="driver-table"><table><thead><tr><th>Race</th><th>Constructor</th><th>Grid</th><th>Finish</th><th>Points</th><th>Status</th></tr></thead><tbody>{rows.map(r=><tr key={r.event_id}><td><Link to={`/seasons/${r.season}/races/${r.event_id}`}>{r.season} · {r.event_name}</Link></td><td>{r.constructor_name||'—'}</td><td>{r.grid_position??'—'}</td><td>{r.finish_position??'—'}</td><td>{r.points??'—'}</td><td>{r.status||'—'}</td></tr>)}</tbody></table></div></div></>:<p>{state.done<events.length?'Searching archive…':'No matching named driver in available summaries.'}</p>}</>:<><label className="driver-controls">Find a driver <input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Name or driver code"/></label><div className="driver-grid">{people.filter(p=>`${p.name} ${p.rows.map(r=>r.driver_code).join(' ')}`.toLowerCase().includes(query.toLowerCase())).map(p=><Link className="driver-card" key={p.id} to={`/drivers/${encodeURIComponent(p.id)}`}><span className="driver-code">{p.rows[0].driver_code||'—'}</span><h2>{p.name}</h2><p>{p.rows[0].constructor_name||'Constructor unavailable'}</p><div><span>{p.entries} entries</span><span>{p.wins} wins</span><span>↗</span></div></Link>)}</div></>}
 <p className="driver-note">Profiles group matching normalized full names, not verified global driver IDs. Entries are archived classifications, not confirmed starts; incomplete coverage may change totals.</p></section>;
}
