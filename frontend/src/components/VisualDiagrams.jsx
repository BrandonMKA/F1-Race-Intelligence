import { teamColor } from '../utils/replayCamera.mjs';
import { tireBreakdown } from '../utils/fieldReview.mjs';
import { useState } from 'react';
import { Link } from 'react-router-dom';

export function RaceDiagrams({ results, laps }) {
  const [selected, setSelected] = useState(null);
  const podium = [2, 1, 3].map(p => results.find(r => r.finish_position === p));
  const driver = results.find(r => r.driver_code === selected) ?? podium[1] ?? results[0];
  const rows = laps.filter(l => l.driver_code === driver?.driver_code);
  const compounds=tireBreakdown(rows);
  return <section className="ri-diagram-grid" aria-label="Race diagrams">
    <article className="ri-diagram"><p className="command-label">01 / CLASSIFICATION</p><h2>Podium</h2><div className="ri-podium">{podium.map((r,i)=><button key={[2,1,3][i]} type="button" style={{'--constructor':teamColor(r?.constructor_name)}} disabled={!r} aria-pressed={!!r&&driver?.driver_code===r.driver_code} onClick={()=>setSelected(r.driver_code)} className={`ri-podium-step ri-place-${[2,1,3][i]}`}><span>{r?.driver_code??'—'}</span><small>{r?.constructor_name??'Unavailable'}</small><b>{[2,1,3][i]}</b></button>)}</div><p>Choose a podium finisher or use the driver menu to inspect recorded tires.</p></article>
    <article className="ri-diagram">
      <p className="command-label">02 / OBSERVED TIRE USAGE</p>
      <header className="wheel-header"><h2>Compound mix</h2>
        <select aria-label="Inspect tire usage" value={driver?.driver_code??''} onChange={e=>setSelected(e.target.value)}>
          {results.map(r=><option key={r.driver_code}>{r.driver_code}</option>)}
        </select>
      </header>
      {rows.length?<div className="ri-wheel-layout">
        <svg viewBox="0 0 160 160" role="img" aria-label={`${driver.driver_code}, ${rows.length} lap records. Counts listed alongside.`}>
          <circle cx="80" cy="80" r="58" fill="none" stroke="var(--border)" strokeWidth="20"/>
          {compounds.map(({name,length,start,color})=><circle key={name} cx="80" cy="80" r="58" fill="none"
            stroke={color} strokeWidth="20" pathLength="100" strokeDasharray={`${length} ${100-length}`}
            strokeDashoffset={-start} transform="rotate(-90 80 80)" className="ri-wheel-segment"/>)}
          <text x="80" y="78" textAnchor="middle" fill="var(--text)" fontSize="24" fontWeight="800">{rows.length}</text>
          <text x="80" y="94" textAnchor="middle" fill="var(--text-muted)" fontSize="9">LAP ROWS</text>
        </svg>
        <div>{compounds.map(({name,color,count})=><div key={name} className="ri-wheel-key">
          <i style={{background:color}}/><span>{name}</span><strong>{count}</strong>
        </div>)}</div>
      </div>:<p role="status">No lap records for this driver.</p>}
      <p>Each archived lap counts once. Unknown compounds stay separate.</p>
    </article>
  </section>;
}
export function SeasonDiagram({ races, season }) {
  const max = Math.max(0,...races.map(r=>r.round_number));
  const byRound = new Map(races.map(r=>[r.round_number,r]));
  return <section className="ri-diagram"><p className="command-label">ARCHIVE / ROUND MAP</p><h2>Season journey</h2><div className="ri-round-map">{Array.from({length:max},(_,i)=>{const r=byRound.get(i+1);return r?<Link className={r.lap_count>0?'ri-round-timing':'ri-round-results'} key={i} to={`/seasons/${season}/races/${r.event_id}`} title={r.event_name}><b>{String(i+1).padStart(2,'0')}</b><small>{r.event_name}</small></Link>:<div key={i} className="ri-round-missing"><b>{String(i+1).padStart(2,'0')}</b><small>Not archived</small></div>})}</div><p>Green: timing rows · amber: classification only · dashed: absent round number. Does not establish later schedule coverage or cancellations.</p></section>;
}
export function PipelineDiagram({ events, manifest }) {
  return <section className="ri-diagram"><p className="command-label">SYSTEM / DATA FLOW</p><h2>From source to screen</h2><div className="ri-flow">{[['01','Providers',`${new Set(events.map(e=>e.source)).size} recorded source labels`],['02','Warehouse','DuckDB · local'],['03','Snapshot',manifest.snapshot_id.slice(0,12)],['04','Application',`${events.length} archived sessions`]].map(([n,title,detail])=><article key={n}><small>{n}</small><strong>{title}</strong><span>{detail}</span></article>)}</div><p>Architecture diagram; not a live health or availability check.</p></section>;
}
