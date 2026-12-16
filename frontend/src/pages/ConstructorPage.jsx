import ProfileReview from '../components/ProfileReview';
import {useEffect,useMemo,useState} from 'react';
import {Link,useParams} from 'react-router-dom';
import {getRaceSummary} from '../api/f1Api';
import {teams,teamMetrics,lineups,headToHead} from '../utils/constructorProfiles.mjs';
import './driverProfiles.css';
import './constructorProfiles.css';
export default function ConstructorPage({events}){
 const {teamId}=useParams();
 const [state,setState]=useState({rows:[],done:0,failed:0});
 const [query,setQuery]=useState('');const [year,setYear]=useState('all');
 const [first,setFirst]=useState('');const [second,setSecond]=useState('');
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
 const all=useMemo(()=>teams(state.rows),[state.rows]);const team=all.find(t=>t.id===teamId);
 const years=team?[...new Set(team.rows.map(r=>r.season))]:[];
 const rows=team?.rows.filter(r=>year==='all'||String(r.season)===year)||[];
 const m=teamMetrics(rows), drivers=lineups(rows);
 const a=drivers.find(d=>d.name===first)||drivers[0];const b=drivers.find(d=>d.name===second&&d!==a)||drivers.find(d=>d!==a);
 const duel=a&&b?headToHead(a.rows,b.rows):null;
 return <section className="driver-workspace constructor-workspace"><header className="driver-intro"><small>RACE INTELLIGENCE / CONSTRUCTORS</small><h1>{team?.name||(teamId?'Constructor profile':'Constructors')}</h1><p>Team performance · Grand Prix archive</p><span role="status">{state.done}/{events.length} summaries scanned · {state.failed} unavailable</span><progress max={events.length||1} value={state.done}/></header>
 {teamId?<><Link to="/constructors">← All constructors</Link>{team?<><div className="driver-controls"><label>Season <select value={year} onChange={e=>{setYear(e.target.value);setFirst('');setSecond('');}}><option value="all">All archived seasons</option>{years.map(y=><option key={y}>{y}</option>)}</select></label></div>
 <div className="driver-metrics">{[['Races',m.races],['Wins',m.wins],['Podiums',m.podiums],['Recorded points',m.points??'—']].map(([k,v])=><article key={k}><small>{k}</small><strong>{v}</strong></article>)}</div>
 <ProfileReview rows={rows} profile={team} summaries={state.rows} team/> <div className="driver-history"><h2>Season performance</h2>{years.filter(y=>year==='all'||String(y)===year).map(y=>{const x=teamMetrics(team.rows.filter(r=>r.season===y));return <div className="driver-season" key={y}><Link to={`/seasons/${y}`}>{y}</Link><div className="driver-bar"><span style={{width:`${x.wins/Math.max(1,x.races)*100}%`}}/></div><span>{x.wins}/{x.races} wins · {x.points??'—'} pts</span></div>})}</div>
 <div className="driver-history"><h2>Driver lineup</h2><div className="constructor-lineup">{drivers.map(d=><Link className="driver-card" key={d.name} to={`/drivers/${encodeURIComponent(d.name.normalize('NFC').toLowerCase())}`}><strong>{d.name}</strong><span>{d.entries} entries · {d.wins} wins · {d.points??'—'} pts</span></Link>)}</div></div>
 {duel&&<div className="driver-history"><h2>Teammate comparison</h2><div className="driver-controls"><label>Driver A <select value={a.name} onChange={e=>setFirst(e.target.value)}>{drivers.map(d=><option key={d.name}>{d.name}</option>)}</select></label><label>Driver B <select value={b.name} onChange={e=>setSecond(e.target.value)}>{drivers.filter(d=>d!==a).map(d=><option key={d.name}>{d.name}</option>)}</select></label></div><div className="constructor-duel"><strong>{duel.wins}</strong><div><span style={{flex:duel.wins}}/><span style={{flex:duel.ties}}/><span style={{flex:duel.losses}}/></div><strong>{duel.losses}</strong></div><p>{duel.ties} ties · {duel.wins+duel.losses+duel.ties} shared races with recorded finishing positions. Not a pace or reliability-adjusted comparison.</p></div>}
 <div className="driver-history"><h2>Race record</h2><div className="driver-table"><table><thead><tr><th>Race</th><th>Driver</th><th>Grid</th><th>Finish</th><th>Points</th><th>Status</th></tr></thead><tbody>{rows.map((r,i)=><tr key={`${r.event_id}-${i}`}><td><Link to={`/seasons/${r.season}/races/${r.event_id}`}>{r.season} · {r.event_name}</Link></td><td>{r.full_name||r.driver_code}</td><td>{r.grid_position??'—'}</td><td>{r.finish_position??'—'}</td><td>{r.points??'—'}</td><td>{r.status||'—'}</td></tr>)}</tbody></table></div></div></>:<p>{state.done<events.length?'Searching archive…':'No matching constructor.'}</p>}</>:<><label className="driver-controls">Find a constructor <input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Team name"/></label><div className="driver-grid">{all.filter(t=>t.name.toLowerCase().includes(query.toLowerCase())).map(t=><Link className="driver-card constructor-card" key={t.id} to={`/constructors/${encodeURIComponent(t.id)}`}><small>CONSTRUCTOR / {t.rows[0].season}</small><h2>{t.name}</h2><strong>{t.wins} <small>WINS</small></strong><div><span>{t.races} races</span><span>{t.podiums} podiums</span><span>↗</span></div></Link>)}</div></>}
 <p className="driver-note">Constructor names are grouped as archived, not merged across ownership or name changes. Points exclude sprints and championship adjustments; {team?`${m.known}/${m.entries} selected entries have recorded points.`:'coverage may be incomplete.'}</p></section>;
}
