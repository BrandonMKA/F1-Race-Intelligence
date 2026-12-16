import {useEffect,useMemo,useState} from 'react';
import {Link,useParams} from 'react-router-dom';
import {getRaceSummary} from '../api/f1Api';
import {venues,fastest} from '../utils/circuitProfiles.mjs';
import Track from '../components/Track';
import './driverProfiles.css';
import './circuitProfiles.css';

const racePath = e => `/seasons/${e.season}/races/${e.event_id}`;
const venuePath = v => `/circuits/${encodeURIComponent(v.id)}`;

function History({venue}) {
  const [state,setState] = useState({rows:[],done:0,failed:0});
  useEffect(()=>{
    const ctrl = new AbortController();
    async function load() {
      const rows=[];
      let failed=0;
      for (let i=0;i<venue.events.length;i+=4) {
        const batch=await Promise.allSettled(venue.events.slice(i,i+4).map(e=>getRaceSummary(e.event_id,ctrl.signal)));
        if (ctrl.signal.aborted) return;
        for (const r of batch) {
          if (r.status==='fulfilled') rows.push(r.value);
          else failed++;
        }
        setState({rows:[...rows],done:rows.length+failed,failed});
      }
    }
    load();
    return ()=>ctrl.abort();
  },[venue]);
  return <section className="driver-history">
    <h2>Fastest observed race laps</h2>
    <p role="status">{state.done} of {venue.events.length} summaries checked · {state.failed} unavailable</p>
    <div className="driver-table"><table>
      <thead><tr><th>Race</th><th>Driver</th><th>Lap</th><th>Time (s)</th></tr></thead>
      <tbody>{state.rows.map(s=>{
        const f=fastest(s);
        return <tr key={s.event.event_id}>
          <td><Link to={racePath(s.event)}>{s.event.season} · {s.event.event_name}</Link></td>
          <td>{f?.driver_code??'—'}</td><td>{f?.lap_number??'—'}</td><td>{f?(f.lap_time_ms/1000).toFixed(3):'—'}</td>
        </tr>;
      })}</tbody>
    </table></div>
    <p>Grouped by Grand Prix name. Venue, layout and regulations may vary between years.</p>
  </section>;
}

export default function CircuitPage({events}) {
  const {venueId}=useParams();
  const all=useMemo(()=>venues(events),[events]);
  const [query,setQuery]=useState('');
  const [selected,setSelected]=useState('');
  const [index,setIndex]=useState(null);
  useEffect(()=>{
    const ctrl=new AbortController();
    fetch(`${import.meta.env.BASE_URL}track-index.json`,{signal:ctrl.signal,cache:'no-store'})
      .then(r=>r.ok&&!r.headers.get('content-type')?.includes('text/html')?r.json():[])
      .then(ids=>setIndex(Array.isArray(ids)?ids:[]))
      .catch(()=>{if (!ctrl.signal.aborted) setIndex([]);});
    return ()=>ctrl.abort();
  },[]);
  const available=e=>e?.capabilities?.replay && index?.includes(e.event_id);
  const mapped=events.filter(available).sort((a,b)=>b.season-a.season||b.round_number-a.round_number);
  const venue=all.find(v=>v.id===venueId);
  const choices=venue ? venue.events : mapped;
  const event=choices.find(e=>e.event_id===selected)||choices.find(available)||choices[0];
  const matches=all.filter(v=>v.name.toLowerCase().includes(query.trim().toLowerCase()))
    .sort((a,b)=>Number(b.events.some(available))-Number(a.events.some(available)));
  if (venueId&&!venue) return <p>No matching Grand Prix. <Link to="/circuits">All races</Link></p>;
  return <section className="ti">
    <header>
      <div><small>{venue?<Link to="/circuits">← Track Intelligence</Link>:'Circuit Explorer'}</small>
        <h1>{venue?.name||'Track Intelligence'}</h1></div>
      {event&&<div className="ti-tools">
        <select aria-label="Recorded race" value={event.event_id} onChange={e=>setSelected(e.target.value)}>
          {choices.map(e=><option key={e.event_id} value={e.event_id}>{e.season} · {venue?`Round ${e.round_number}`:e.event_name}{available(e)?'':' · Archive'}</option>)}
        </select>
        <Link to={racePath(event)}>Race Center ↗</Link>
      </div>}
    </header>
    {!index?<p role="status">Checking available recordings…</p>:available(event)?
      <Track key={event.event_id} event={event}/>:
      <p className="ti-empty">{event && !event.capabilities.replay ? event.capabilities.reason : 'No coordinate recording indexed for this selection.'} Race history remains available below.</p>}
    {venue?<History venue={venue}/>:<>
      <div className="ti-directory">
        <h2>Grand Prix archive</h2>
        <input type="search" aria-label="Find a Grand Prix" placeholder="Find a Grand Prix" value={query} onChange={e=>setQuery(e.target.value)}/>
      </div>
      <div className="ti-list">{matches.map(v=><Link key={v.id} to={venuePath(v)}>
        <strong>{v.name}</strong><span>{v.events.some(available)?'Track data · ':''}{v.events.length} {v.events.length===1?'race':'races'} ↗</span>
      </Link>)}{!matches.length&&<p>No matching Grand Prix.</p>}</div>
    </>}
  </section>;
}
