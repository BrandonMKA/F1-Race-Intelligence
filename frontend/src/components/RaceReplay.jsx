import { useEffect, useMemo, useState } from 'react';
import { buildReplay, stepLap } from '../utils/replay.mjs';
import { clock } from '../utils/raceMetrics.mjs';
import './race-replay.css';
import './replay-continuity.css';
import './unified-replay.css';
import TireBadge from './TireBadge.jsx';
import {useSlidingRows} from '../hooks/useSlidingRows.js';
import {lapState,outcome} from '../utils/replayContinuity.mjs';

function Player({ model, results }) {
  const {frames,drivers,last}=model;
  const [lap,setLap]=useState(1);
  const [playing,setPlaying]=useState(false);
  const [speed,setSpeed]=useState(1);
  const [focus,setFocus]=useState('');
  const active=Math.min(lap,last);
  const frame=frames[active-1];
  const tableBody=useSlidingRows(frame.rows.map(r=>r.code));
  const byCode=useMemo(()=>new Map(results.map(r=>[r.driver_code,r])),[results]);
  const lastLaps=useMemo(()=>{const m=new Map();for(const f of frames)for(const r of f.rows)if(r.recorded)m.set(r.code,f.lap);return m;},[frames]);
  const state=r=>lapState(r,active,lastLaps.get(r.code)??0,byCode.get(r.code)?.status);
  useEffect(()=>{
    if(!playing || active>=last)return;
    const timer=setTimeout(()=>setLap(v=>stepLap(v,last)),1000/speed);
    return ()=>clearTimeout(timer);
  },[playing,active,last,speed]);
  const running=playing&&active<last;
  const seek=value=>{setPlaying(false);setLap(stepLap(value,last,0));};
  return <section className="rp-shell" aria-label="Race replay">
    <header className="rp-head"><div><p className="command-label">REPLAY / OBSERVED LAP POSITIONS</p><h2>Race progression</h2><p>Lap-index playback · not a synchronized race clock or GPS reconstruction.</p></div><div className="rp-counter"><small>RECORDED LAP</small><strong>{String(active).padStart(2,'0')}<span> / {last}</span></strong></div></header>
    <div className="rp-controls"><button type="button" onClick={()=>seek(1)}>↺ Restart</button><button type="button" disabled={active===1} onClick={()=>seek(active-1)}>← Previous</button><button type="button" className="rp-play" onClick={()=>{if(active===last){setLap(1);setPlaying(true);}else setPlaying(!running);}}>{running?'Ⅱ Pause':'▶ Play'}</button><button type="button" disabled={active===last} onClick={()=>seek(active+1)}>Next →</button><label>Speed <select value={speed} onChange={e=>setSpeed(Number(e.target.value))}>{[.5,1,2,4].map(v=><option key={v} value={v}>{v}×</option>)}</select></label><label>Highlight <select value={focus} onChange={e=>setFocus(e.target.value)}><option value="">All drivers</option>{drivers.map(d=><option key={d}>{d}</option>)}</select></label></div>
    <label className="rp-slider">Timeline <input type="range" min="1" max={last} value={active} onChange={e=>seek(Number(e.target.value))}/></label>
    <div className="rp-coverage" aria-label="Position coverage by lap">{frames.map(f=><button type="button" key={f.lap} aria-label={`Lap ${f.lap}, ${f.known} known positions`} aria-current={f.lap===active?'step':undefined} title={`Lap ${f.lap}: ${f.known}/${drivers.length} positions`} style={{'--coverage':f.known/Math.max(1,drivers.length)}} onClick={()=>seek(f.lap)}/>)}</div>
    <div className="rp-grid unified-lap-only"><div className="rp-panel"><p className="command-label">LAP TIMING TOWER</p><div className="table-wrapper"><table><thead><tr><th>Pos</th><th>Driver</th><th>Δ rank*</th><th>Lap time</th><th>Tire</th><th>Replay status</th></tr></thead><tbody ref={tableBody}>{frame.rows.map(r=><tr key={r.code} data-driver={r.code} className={focus===r.code?'rp-row-focus':''}><td>{r.position??'—'}</td><td><button type="button" className="rp-driver" aria-pressed={focus===r.code} onClick={()=>setFocus(focus===r.code?'':r.code)}>{r.code}</button></td><td>{r.gain===null?'—':r.gain>0?`+${r.gain}`:r.gain}</td><td>{clock(r.time)}</td><td><TireBadge compound={r.compound} lap={active}/></td><td className="rp-status-cell">{state(r)}<small>Result: {outcome(byCode.get(r.code)?.status).label}</small></td></tr>)}</tbody></table></div><p className="rp-note">*Rank difference from the previous recorded lap, not confirmed overtakes. Missing observations are not carried forward. Equal positions may occur because driver laps are not simultaneous. A DNF label is based on final classification and the last recorded driver lap, not a verified retirement lap.</p></div></div>
  </section>;
}
export default function RaceReplay({results,laps,event}) {
  const model=useMemo(()=>buildReplay(results,laps),[results,laps]);
  if(!model.frames.some(f=>f.known))return <section className="rp-shell"><p className="command-label">REPLAY</p><h2>Race progression</h2><p>No observed lap positions available for this race.</p></section>;
  return <Player key={event.event_id} model={model} results={results}/>;
}
