import { requireRecording } from '../api/capabilities.mjs';
import { useEffect, useState } from 'react';
import { loadPackedTrace } from '../utils/packedTelemetry.mjs';
import { sameSession, validateIdentity, validateTrace } from '../utils/lapClock.mjs';
import LapReview from './LapReview';
import './telemetry-lab.css';

async function localJSON(event,code,key,packed=false) {
  requireRecording(event, 'telemetry');
  const directory=packed?'telemetry-packed':'telemetry-local';
  const response=await fetch(`${import.meta.env.BASE_URL}${directory}/${event.event_id}/${code}-${key}.json`,{cache:'no-store'});
  if (!response.ok || response.headers.get('content-type')?.includes('text/html')) throw Error('File unavailable');
  return response.json();
}

export default function TelemetryLab({event,results,laps}) {
  const [first,setFirst]=useState(results[0]?.driver_code??'');
  const [second,setSecond]=useState(results[1]?.driver_code??'');
  const [lap,setLap]=useState(5);
  const [records,setRecords]=useState([]);
  const [status,setStatus]=useState('');
  const [busy,setBusy]=useState(false);
  const [known,setKnown]=useState(null);
  const [indexedEvent,setIndexedEvent]=useState(null);
  const enabled=import.meta.env.DEV||indexedEvent===event.event_id;
  useEffect(()=>{
    if (import.meta.env.DEV) return;
    const ctrl=new AbortController();
    fetch(`${import.meta.env.BASE_URL}telemetry-index.json`,{signal:ctrl.signal,cache:'no-store'})
      .then(r=>r.ok&&!r.headers.get('content-type')?.includes('text/html')?r.json():[])
      .then(ids=>{if (!ctrl.signal.aborted) setIndexedEvent(Array.isArray(ids)&&ids.includes(event.event_id)?event.event_id:null);})
      .catch(()=>{if (!ctrl.signal.aborted) setIndexedEvent(null);});
    return ()=>ctrl.abort();
  },[event.event_id]);
  const codes=[...new Set([first,second].filter(Boolean))];
  const driver=code=>results.find(r=>r.driver_code===code);
  function reset() {
    setRecords([]);
    setStatus('');
  }
  async function discoverLocal() {
    setBusy(true);reset();setKnown(null);
    try {
      const lists=await Promise.all(codes.map(async code=>{
        const r=await localJSON(event,code,'availability',true).catch(error=>{if (!import.meta.env.DEV) throw error; return localJSON(event,code,'availability');});
        validateIdentity(r,event,driver(code),'availability');
        if (!Array.isArray(r.eligible)||!r.eligible.every(n=>Number.isInteger(n)&&n>=1&&n<=300))
          throw Error('Invalid local lap index');
        return r;
      }));
      if (!sameSession(lists)) throw Error('Conflicting session or driver numbers');
      const common=lists[0].eligible.filter(n=>lists.every(list=>list.eligible.includes(n)));
      setKnown(common);
      if (common.length&&!common.includes(lap)) setLap(common[0]);
      setStatus(common.length?`${common.length} eligible laps. Load traces to check recorded samples.`:'No common eligible laps.');
    } catch(error) { setStatus(error.message); }
    finally { setBusy(false); }
  }
  async function load() {
    setBusy(true);reset();
    try {
      const found=[],issues=[];
      for (const code of codes) {
        try {
          const trace=await loadPackedTrace(import.meta.env.BASE_URL,event,code,lap)
            .catch(error=>{if (!import.meta.env.DEV) throw error; return localJSON(event,code,lap);});
          found.push(validateTrace(trace,event,driver(code),lap));
        } catch(error) { issues.push(code+' · '+error.message); }
      }
      if (!sameSession(found)) {
        setStatus('Conflicting session or driver numbers. Load one driver at a time.');
        return;
      }
      setRecords(found);
      setStatus(issues.length?issues.join(' / '):'OpenF1 · '+found.map(r=>r.driver_code).join(' + ')+' · Lap '+lap);
    } finally { setBusy(false); }
  }
  const changeLap=e=>{setLap(Number(e.target.value));reset();};
  return <section className="rc-panel tl-shell">
    <p className="command-label">Engineering / Telemetry Lab</p>
    <h2>Lap comparison</h2>
    <p className="rc-muted">Compare elapsed time from each driver’s start. Equal times can represent different track positions. Brake values are raw signals.</p>
    <div className="tl-controls">
      {[[first,setFirst,'Driver A',second],[second,setSecond,'Driver B',first]].map(([value,set,label,other])=>
        <label key={label}>{label}<select disabled={busy} value={value} onChange={e=>{set(e.target.value);reset();setKnown(null);}}>
          <option value="">None</option>
          {results.map(r=><option key={r.driver_code} disabled={r.driver_code===other}>{r.driver_code}</option>)}
        </select></label>)}
      <label>Lap{known?<select disabled={busy||!known.length} value={known.length?lap:''} onChange={changeLap}>
        {!known.length&&<option value="">No common laps</option>}{known.map(n=><option key={n} value={n}>Lap {n}</option>)}
      </select>:<input disabled={busy} type="number" min="1" max="300" value={lap}
        onBlur={()=>{if (!lap) setLap(1);}}
        onChange={e=>{setLap(e.target.value===''?'':Math.max(1,Math.min(300,Math.trunc(Number(e.target.value)||1))));reset();}}/>}</label>
      {enabled&&<>
        <button disabled={busy||!codes.length} onClick={known?()=>{setKnown(null);reset();}:discoverLocal}>{known?'Manual lap':'Discover available laps'}</button>
        <button className="load-signals" disabled={busy||!lap||!codes.length||(known&&!known.includes(lap))} onClick={load}>{busy?'Loading…':'Load traces'}</button>
      </>}
    </div>
    <p role="status">{status|| (enabled?'Load available traces to inspect recorded channels.':'Detailed telemetry is not included for this race in this build.')}</p>
    {!!lap&&<LapReview key={[...codes,lap,records.length].join('-')} laps={laps} codes={codes} lap={lap} records={records}/>}
  </section>;
}
