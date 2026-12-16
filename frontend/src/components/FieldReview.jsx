import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { gridChanges, positionLabel, roundResults } from '../utils/fieldReview.mjs';
import { teamColor } from '../utils/replayCamera.mjs';
import { clock } from '../utils/raceMetrics.mjs';
import './fieldReview.css';

const raceLink = event => `/seasons/${event.season}/races/${event.event_id}`;

export function SeasonForm({history,drivers}) {
  const rounds=useMemo(()=>roundResults(history),[history]);
  const [index,setIndex]=useState(0);
  const [expanded,setExpanded]=useState(false);
  if (!rounds.length || !drivers.length) return null;
  const selected=rounds[index];
  const winner=selected&&[...selected.drivers.values()].find(d=>d.finish_position===1);
  return <section className="season-form">
    <header className="form-head">
      <div><small>Classification / By round</small><h2>Finishing positions</h2></div>
      <button type="button" aria-expanded={expanded} onClick={()=>setExpanded(!expanded)}>{expanded?'Top five':'All drivers'}</button>
    </header>
    <div className="form-scroll" tabIndex={0} role="region" aria-label="Finishing positions by round">
      <table className="form-grid" aria-label="Driver classification by round">
        <thead><tr>
        <th scope="col">Round</th>
        {rounds.map((round,i)=><th scope="col" key={i}><button type="button" aria-pressed={i===index}
          aria-label={`Round ${i+1}, ${round?.event.event_name??'missing'}`} onClick={()=>setIndex(i)}>{i+1}</button></th>)}
        </tr></thead><tbody>
        {drivers.slice(0,expanded?drivers.length:5).map(driver=>
          <tr key={driver.code}>
            <th scope="row" title={driver.name}>{driver.code}</th>
            {rounds.map((round,i)=>{
              const r=round?.drivers.get(driver.code);
              const pos=positionLabel(r?.finish_position);
              return <td key={i} className={i===index?'focused':''} data-place={pos}
                title={`${driver.name} · ${round?.event.event_name??'Missing round'} · ${pos} · ${r?.status??'No status'}`}>
                {pos.startsWith('P')?r.finish_position:'—'}
              </td>;
            })}
          </tr>)}
        </tbody>
      </table>
    </div>
    <div className="round-summary" aria-live="polite">
      <b>R{index+1}</b>
      {selected?<><Link to={raceLink(selected.event)}>{selected.event.event_name} ↗</Link>
        <span>Winner · {winner?.full_name||winner?.driver_code||'Unavailable'}</span></>:'Round missing from archive'}
    </div>
    <p>Choose a round number to open its summary. Drivers are ordered by archived race points. Gold marks wins, teal marks other podiums and dashes indicate missing positions.</p>
  </section>;
}

export function FieldChart({metrics}) {
  const field=useMemo(()=>gridChanges(metrics),[metrics]);
  const [code,setCode]=useState('');
  if (!field.length) return null;
  const driver=field.find(d=>d.driver_code===code)??field[0];
  const last=Math.max(2,...field.flatMap(r=>[r.grid_position,r.finish_position]));
  const y=rank=>16+320*(rank-1)/(last-1);
  const path=r=>`M32 ${y(r.grid_position)} C215 ${y(r.grid_position)}, 265 ${y(r.finish_position)}, 448 ${y(r.finish_position)}`;
  return <section className="field-chart">
    <header className="field-head">
      <div><small>Classification / Net change</small><h2>Grid to finish</h2></div>
      <select aria-label="Inspect driver movement" value={driver.driver_code} onChange={e=>setCode(e.target.value)}>
        {field.map(r=><option key={r.driver_code} value={r.driver_code}>{r.driver_code} · {r.change>0?'+':''}{r.change}</option>)}
      </select>
    </header>
    <div className="movement">
      <div>
        <div className="movement-axis"><span>Grid</span><span>Finish</span></div>
        <svg viewBox="0 0 480 352" role="img" aria-label={`${driver.driver_code} from grid position ${driver.grid_position} to classification position ${driver.finish_position}`}>
          {Array.from({length:last},(_,i)=>i+1).filter(n=>n===1||n%5===0).map(n=>
            <g key={n}><path d={`M32 ${y(n)}H448`} stroke="var(--border)" strokeDasharray="2 5"/>
              <text x="1" y={y(n)+5}>{n}</text><text x="479" textAnchor="end" y={y(n)+5}>{n}</text></g>)}
          {field.map(r=><path key={r.driver_code} d={path(r)} fill="none" stroke={teamColor(r.constructor_name)} opacity=".34" strokeWidth="2"/>)}
          <path className="movement-line" key={driver.driver_code} d={path(driver)} fill="none" stroke="var(--text)" strokeWidth="4" pathLength="1"/>
          {[driver.grid_position,driver.finish_position].map((n,i)=>
            <circle key={i} cx={i?448:32} cy={y(n)} r="7" fill={teamColor(driver.constructor_name)} stroke="var(--text)" strokeWidth="2"/>)}
          {field.map(r=><path key={r.driver_code} d={path(r)} fill="none" stroke="transparent" strokeWidth="14" cursor="pointer"
            onClick={()=>setCode(r.driver_code)}><title>{r.driver_code} · {r.grid_position} → {r.finish_position}</title></path>)}
        </svg>
      </div>
      <div className="movement-detail" aria-live="polite">
        <strong style={{borderColor:teamColor(driver.constructor_name)}}>{driver.full_name||driver.driver_code}</strong>
        <span>{driver.constructor_name} · {driver.status||'Status unavailable'}</span>
        <h3>{positionLabel(driver.grid_position)} → {positionLabel(driver.finish_position)}</h3>
        <b>{driver.change>0?'+':''}{driver.change} net positions</b>
        <dl><dt>Best recorded lap</dt><dd>{clock(driver.fastest)}</dd>
          <dt>Race points</dt><dd>{driver.points??'—'}</dd></dl>
        <p>Select a line or choose a driver. Lines connect grid and final positions only. They do not show overtakes. {metrics.length>field.length&&`${metrics.length-field.length} entries lack a positive position at both ends and are excluded.`}</p>
      </div>
    </div>
  </section>;
}
