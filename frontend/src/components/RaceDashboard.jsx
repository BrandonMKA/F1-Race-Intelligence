import { useActiveTab } from '../hooks/useActiveTab';
import HistoricalRace from './HistoricalRace';
import { resolveWorkspace } from '../utils/raceWorkspace.mjs';
import RaceMatrix from './RaceMatrix';
import {useSearchParams} from 'react-router-dom';
import { useMemo, useState, useRef } from 'react';
import { useEventData } from '../hooks/useEventData';
import LoadingState from './LoadingState';
import TelemetryLab from './TelemetryLab';
import UnifiedReplay from './UnifiedReplay';
import StrategyLab from './StrategyLab';
import PredictionLab from './PredictionLab';
import './race-workspaces.css';
import ResultsTable from './ResultsTable';
import { FieldChart } from './FieldReview';
import { RaceDiagrams } from './VisualDiagrams';
import ConstructorTable from './ConstructorTable';
import { raceMetrics, series, segments, clock } from '../utils/raceMetrics.mjs';
const colors=['#ff5963','#38bdf8','#e8b54a','#a78bfa'];
function Trace({ drivers, field, from, to }) {
  const [cursor,setCursor]=useState(null);
  const activeLap=Math.max(from,Math.min(to,cursor??from));
  const traces=drivers.map(d=>series(d.rows,field,from,to));
  const values=traces.flat().map(p=>p.value).filter(v=>v!==null);
  if(!values.length)return <p className="rc-empty">No observed values in this range.</p>;
  const low=Math.min(...values), high=Math.max(...values);
  const position=field==='position';
  const x=p=>52+(p.lap-from)/Math.max(1,to-from)*680;
  const y=p=>18+(position?(p.value-low):(high-p.value))/Math.max(1,high-low)*190;
  return <><div className="rc-chart-interactive"><svg key={`${field}-${from}-${to}-${drivers.map(d=>d.driver_code).join('-')}`} className="rc-chart rc-reveal" viewBox="0 0 760 250" role="img" aria-label={position?'Observed lap positions; gaps indicate missing values':'Observed lap times; gaps indicate missing values'}>
    {[0,1,2,3,4].map(i=>{const v=position?low+(high-low)*i/4:high-(high-low)*i/4;return <g key={i}><path d={`M52 ${18+i*47.5}H732`} stroke="var(--border)"/><text x="45" y={22+i*47.5} textAnchor="end">{position?Math.round(v):clock(v)}</text></g>})}
    {traces.map((points,i)=>segments(points).map((part,j)=><g key={`${i}-${j}`}><polyline points={part.map(p=>`${x(p)},${y(p)}`).join(' ')} fill="none" stroke={colors[i]} strokeWidth="2.3" pathLength="1" className="rc-draw"/>{part.map(p=><circle key={p.lap} cx={x(p)} cy={y(p)} r="2" fill={colors[i]}><title>{drivers[i].driver_code} · Lap {p.lap} · {position?p.value:clock(p.value)}</title></circle>)}</g>))}
    <path d={`M${x({lap:activeLap})} 18V208`} stroke="var(--text-muted)" strokeDasharray="4 4" pointerEvents="none"/>
    {traces.map((points,i)=>{const p=points.find(p=>p.lap===activeLap&&p.value!==null);return p?<circle key={drivers[i].driver_code} cx={x(p)} cy={y(p)} r="5" fill={colors[i]} stroke="var(--surface)" strokeWidth="2"/>:null})}
    <rect x="52" y="18" width="680" height="190" fill="transparent" className="rc-hit" onPointerMove={e=>{const svg=e.currentTarget.ownerSVGElement;const matrix=svg.getScreenCTM();if(!matrix)return;const point=new DOMPoint(e.clientX,e.clientY).matrixTransform(matrix.inverse());setCursor(Math.max(from,Math.min(to,Math.round(from+(point.x-52)/680*(to-from)))));}} onPointerDown={e=>{const svg=e.currentTarget.ownerSVGElement;const matrix=svg.getScreenCTM();if(!matrix)return;const point=new DOMPoint(e.clientX,e.clientY).matrixTransform(matrix.inverse());setCursor(Math.max(from,Math.min(to,Math.round(from+(point.x-52)/680*(to-from)))));}}/>
    <text x="52" y="236">Lap {from}</text><text x="732" y="236" textAnchor="end">Lap {to}</text>
  </svg></div><div className="rc-scrub"><label>Inspect lap <strong>{activeLap}</strong><input aria-label="Inspect lap" type="range" min={from} max={to} value={activeLap} onChange={e=>setCursor(Number(e.target.value))}/></label><div className="rc-readouts">{drivers.map((d,i)=>{const p=traces[i].find(p=>p.lap===activeLap);return <div key={d.driver_code} style={{'--trace-color':colors[i]}}><small>{d.driver_code}</small><strong>{p?.value==null?'Unavailable':position?`P${p.value}`:clock(p.value)}</strong></div>})}</div></div><div className="rc-legend">{drivers.map((d,i)=><span key={d.driver_code}><i style={{background:colors[i]}}/>{d.driver_code}</span>)}</div></>;
}
function Workstation({ data }) {
  const {event,results,laps,constructors,stints}=data;
  const metrics=useMemo(()=>raceMetrics(laps,results),[laps,results]);
  const maxLap=laps.reduce((m,l)=>Math.max(m,l.lap_number),1);
  const [selected,setSelected]=useState(()=>results.slice(0,2).map(r=>r.driver_code));
  const [tab,setTab]=useState('pace');
  const [params,change]=useSearchParams();
  const view=params.get('view');
  const historical=!event.capabilities.replay&&!event.capabilities.telemetry;
  const {available, workspace, notice}=resolveWorkspace(event,laps.length,view,params.has('strategy'));
  const setWorkspace=id=>change(id==='overview'?{}:{view:id});
  const [from,setFrom]=useState(1),[to,setTo]=useState(maxLap);
  const paceButton=useRef(null);
  const workspaceBar=useRef(null);
  useActiveTab(workspaceBar, '[aria-pressed="true"]', workspace, event.event_id);
  const inspectLap=(code,lap)=>{
    setSelected([code]);
    setFrom(Math.max(1,lap-5));
    setTo(Math.min(maxLap,lap+5));
    setTab('pace');
    setWorkspace('pace');
    paceButton.current?.focus();
  };
  const chosen=selected.map(c=>metrics.find(d=>d.driver_code===c)).filter(Boolean);
  const winner=metrics.find(d=>d.finish_position===1);
  const fastest=metrics.filter(d=>d.fastest!==null).sort((a,b)=>a.fastest-b.fastest)[0];
  const toggle=c=>setSelected(old=>old.includes(c)?old.filter(x=>x!==c):old.length<4?[...old,c]:old);
  return <div className="rc-shell">
    <header className="rc-hero"><div><p className="command-label">RACE CENTER / {event.season} / ROUND {event.round_number}</p><h1>{event.event_name}</h1><p>Historical race analysis · {event.source || 'Source unavailable'}</p></div><div aria-hidden="true" className="rc-round">{String(event.round_number).padStart(2,'0')}</div></header>
    <div className="rc-metrics">{[['Winner',winner?.driver_code??'—'],[fastest?'Fastest observed · '+fastest.driver_code:'Fastest observed',clock(fastest?.fastest)],['Lap records',laps.length.toLocaleString()],['Drivers',results.length]].map(([label,value])=><article key={label}><small>{label}</small><strong>{value}</strong></article>)}</div>
    {!laps.length&&<p role="status" className="rc-notice">Classification only. Detailed timing has not been acquired for this race.</p>}
    {notice&&<p role="status" className="rc-notice">{notice}</p>}
    {historical&&!notice&&<p className="rc-notice">Analysis workspace · {event.capabilities.reason}</p>}
    <nav ref={workspaceBar} className="race-workspace-nav" aria-label="Race workspaces">{available.map(([id,label])=><button key={id} ref={id==='pace'?paceButton:null} type="button" aria-pressed={workspace===id} onClick={()=>setWorkspace(id)}>{label}</button>)}</nav>
    <div key={workspace} className="race-workspace-content">
    {workspace==='pace'&&(<div className="rc-workbench"><aside className="rc-panel"><p className="command-label">TIMING TOWER</p><h2>Driver selection</h2><p className="rc-muted">Compare up to four drivers.</p><div className="rc-tower">{metrics.map(d=><button type="button" key={d.driver_code} aria-pressed={selected.includes(d.driver_code)} disabled={!selected.includes(d.driver_code)&&selected.length>=4} onClick={()=>toggle(d.driver_code)}><span>{d.finish_position??'—'}</span><strong>{d.driver_code}</strong><span>{clock(d.fastest)}</span></button>)}</div></aside>
    <section className="rc-panel rc-analysis"><p className="command-label">ANALYSIS WORKSPACE</p><div className="rc-tabs">{[['pace','Lap pace'],['position','Position'],['sectors','Sectors'],['strategy','Strategy']].map(([id,label])=><button key={id} type="button" aria-pressed={tab===id} onClick={()=>setTab(id)}>{label}</button>)}</div>
    <div className="rc-tab-content" key={tab}>
    {['pace','position'].includes(tab)&&<><div className="rc-range"><label>From lap <input type="number" min="1" max={to} value={from} onChange={e=>setFrom(Math.max(1,Math.min(to,Number(e.target.value)||1)))}/></label><label>To lap <input type="number" min={from} max={maxLap} value={to} onChange={e=>setTo(Math.max(from,Math.min(maxLap,Number(e.target.value)||from)))}/></label><button type="button" onClick={()=>{setFrom(1);setTo(maxLap)}}>Reset</button></div><Trace drivers={chosen} field={tab==='pace'?'lap_time_ms':'position'} from={from} to={to}/><p className="rc-muted">Observed samples only. Missing laps are not interpolated; lap pace includes pit laps.</p><details><summary>View observed data table</summary><div className="table-wrapper" tabIndex={0}><table><thead><tr><th>Driver</th><th>Lap</th><th>{tab==='pace'?'Lap time':'Position'}</th></tr></thead><tbody>{chosen.flatMap(d=>d.rows.filter(l=>l.lap_number>=from&&l.lap_number<=to).map(l=><tr key={`${d.driver_code}-${l.lap_number}`}><td>{d.driver_code}</td><td>{l.lap_number}</td><td>{tab==='pace'?clock(l.lap_time_ms):l.position??'—'}</td></tr>))}</tbody></table></div></details></>}
    {tab==='sectors'&&<><h2>Best observed sectors</h2><div className="table-wrapper" tabIndex={0}><table><thead><tr><th>Driver</th><th>S1</th><th>S2</th><th>S3</th></tr></thead><tbody>{chosen.map(d=><tr key={d.driver_code}><td>{d.driver_code}</td>{d.sectors.map((v,i)=><td key={i}>{clock(v)}</td>)}</tr>)}</tbody></table></div><p className="rc-muted">Sector minima can come from different laps; unavailable values remain unknown.</p></>}
    {tab==='strategy'&&<><h2>Observed tire strategy</h2>{chosen.map(d=><div className="rc-strategy" key={d.driver_code}><strong>{d.driver_code}</strong><div className="rc-track" aria-label={`${d.driver_code} observed tire compounds`}>{d.rows.filter(l=>l.compound&&l.stint_number!==null).map(l=><span key={l.lap_number} className={`rc-tire tire-${String(l.compound).toLowerCase()}`} style={{left:`${(l.lap_number-1)/maxLap*100}%`,width:`${100/maxLap}%`}} title={`Lap ${l.lap_number}: ${l.compound}`}/>)}</div><small>{d.pitKnown?`${d.pitIn} observed pit-in flags (${d.pitKnown}/${d.rows.length} known)`:'Pit flags unavailable'}</small></div>)}<p className="rc-muted">Blank segments indicate missing compound/stint observations. Pit-in flags are not measured pit-stop durations.</p><div className="table-wrapper" tabIndex={0}><table><thead><tr><th>Driver</th><th>Stint</th><th>Compound</th><th>Observed laps</th></tr></thead><tbody>{stints.filter(s=>selected.includes(s.driver_code)).map(s=><tr key={`${s.driver_code}-${s.stint_number}-${s.compound}`}><td>{s.driver_code}</td><td>{s.stint_number}</td><td>{s.compound}</td><td>{s.lap_count}</td></tr>)}</tbody></table></div></>}
    </div><h2>Driver comparison</h2><div className="table-wrapper" tabIndex={0}><table><thead><tr><th>Driver</th><th>Best lap</th><th>Median non-pit*</th><th>Grid gain</th></tr></thead><tbody>{chosen.map(d=><tr key={d.driver_code}><td>{d.driver_code}</td><td>{clock(d.fastest)}</td><td>{clock(d.median)}</td><td>{d.gain??'—'}</td></tr>)}</tbody></table></div><p className="rc-muted">*Only timed laps with both pit flags explicitly false; {chosen.map(d=>`${d.driver_code}: ${d.clean}/${d.timed}`).join(' · ') || 'no drivers selected'}. Not corrected for fuel, traffic or safety cars.</p></section></div>
     )}
    {workspace==='overview'&&<>
      {historical&&<HistoricalRace event={event} metrics={metrics} Trace={Trace} maxLap={maxLap}
        compare={(codes,field)=>{setSelected(codes);setTab(field==='position'?'position':'pace');setFrom(1);setTo(maxLap);setWorkspace('pace');paceButton.current?.focus();}}/>}
      {laps.length>0&&<><RaceMatrix key={event.event_id} metrics={metrics} inspect={inspectLap}/><RaceDiagrams results={results} laps={laps}/></>}<FieldChart metrics={metrics}/><ResultsTable results={results}/><ConstructorTable constructors={constructors}/></>}
    {workspace==='telemetry'&&<TelemetryLab event={event} results={results} laps={laps}/>}
    {workspace==='replay'&&<UnifiedReplay key={event.event_id} event={event} results={results} laps={laps}/>}
    {workspace==='strategy'&&<StrategyLab event={event} results={results} laps={laps}/>}
    {workspace==='predictions'&&<PredictionLab event={event} results={results}/>}
    </div></div>;
}
export default function RaceDashboard({eventId}) {
  const data=useEventData(eventId);
  if(data.isLoading)return <LoadingState message="Loading race results and analytical records…"/>;
  if(data.error)return <section className="error-panel race-load-error"><div role="alert"><h2>Race records unavailable</h2><p>{data.error}</p></div><button className="theme-toggle" type="button" onClick={data.retry}>Retry race loading</button></section>;
  if(!data.event)return null;
  return <Workstation key={eventId} data={data}/>;
}
