import { Link } from 'react-router-dom';
import { useState } from 'react';
import { identity } from '../utils/driverProfiles.mjs';
import { clock } from '../utils/raceMetrics.mjs';
import './historicalRace.css';

export default function HistoricalRace({ metrics, event, compare, Trace, maxLap }) {
  const options = metrics.filter(d => d.timed || d.rows.some(l => l.position > 0));
  const [a, pickA] = useState(options[0]?.driver_code);
  const [b, pickB] = useState(options[1]?.driver_code);
  const [mode, setMode] = useState('position');
  const pair = [a,b].map(code => options.find(d => d.driver_code === code)).filter(Boolean);
  const fields = [['position','Position'],['lap_time_ms','Lap time']]
    .filter(([key]) => pair.some(d => d.rows.some(l => l[key] > 0)));
  const field = fields.find(([key]) => key === mode)?.[0] || fields[0]?.[0];
  const names = pair.map(identity);
  const query = new URLSearchParams({a:names[0] || '', b:names[1] || ''});
  const hasSectors = pair.some(d => d.sectors.some(Number.isFinite));
  if (!field) return <p className="rc-notice">
    <Link to={'/seasons/'+event.season}>Explore the {event.season} season standings ↗</Link>
  </p>;
  return <section className="archive-duel" aria-label="Historical race analysis">
    <div className="rc-panel">
      <p className="command-label">Race archive / {event.season}</p>
      <h2>Race progression</h2>
      {field && <>
        <div className="archive-controls">
          {pair.map((d,i) => <label key={i}>Driver {i ? 'B' : 'A'}
            <select value={d.driver_code} onChange={e => (i ? pickB : pickA)(e.target.value)}>
              {options.map(o => <option key={o.driver_code} value={o.driver_code}
                disabled={o.driver_code === pair[1-i]?.driver_code}>{o.driver_code} · {o.full_name}</option>)}
            </select>
          </label>)}
          <div className="rc-tabs">{fields.map(([key,label]) => <button key={key} type="button"
            aria-pressed={field === key} onClick={() => setMode(key)}>{label}</button>)}</div>
        </div>
        <Trace drivers={pair} field={field} from={1} to={maxLap}/>
        <p className="rc-muted">Recorded laps only. Gaps mark missing observations. Lap times include pit laps.</p>
        <button className="archive-inspect" type="button" onClick={() => compare(pair.map(d => d.driver_code),field)}>
          Inspect laps and timing table ↗
        </button>
      </>}
    </div>
    <aside className="rc-panel">
      <p className="command-label">Race statistics</p>
      {pair.length > 0 && <table>
        <thead><tr><th scope="col">Measure</th>{pair.map(d => <th scope="col" key={d.driver_code}>{d.driver_code}</th>)}</tr></thead>
        <tbody>{[
          ['Grid',d => d.grid_position > 0 ? d.grid_position : '—'],
          ['Finish',d => d.finish_position ?? '—'],
          ['Best lap',d => clock(d.fastest)],
          ['Median¹',d => clock(d.median)],
          ...(hasSectors ? [0,1,2].map(i => ['Best S'+(i+1),d => clock(d.sectors[i])]) : []),
          ['Points',d => d.points ?? '—'],
        ].map(([label,value]) => <tr key={label}><th scope="row">{label}</th>
          {pair.map(d => <td key={d.driver_code}>{value(d)}</td>)}</tr>)}</tbody>
      </table>}
      {!!pair.length && <p className="rc-muted">¹ Only timed laps with both pit flags known and clear. Sector minima can occur on different laps.</p>}
      {names.length === 2 && names.every(Boolean) && <Link to={'/research?'+query}>Compare across seasons ↗</Link>}
      <Link to={'/seasons/'+event.season}>Explore the {event.season} season ↗</Link>
    </aside>
  </section>;
}
