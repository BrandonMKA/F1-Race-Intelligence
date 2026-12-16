import { useSearchParams } from 'react-router-dom';
import { update } from '../utils/notebook.mjs';
import { useNotebook } from '../hooks/useNotebook';
import PitWindows from './PitWindows';
import { useState } from 'react';
import { baseline, simulate } from '../utils/strategy.mjs';
import './strategy-lab.css';
import { PitInstrument } from './EngineeringVisuals.jsx';
const defaults = {
  SOFT: { offset: -0.6, degradation: 0.12 },
  MEDIUM: { offset: 0, degradation: 0.07 },
  HARD: { offset: 0.5, degradation: 0.035 },
};
const colors = { SOFT: '#ff5963', MEDIUM: '#e8b54a', HARD: '#a9b2c0' };
const fmt = (s) => `${s.toFixed(2)} s`;
function Lab({ event, results, laps, distance }) {
  const { plans } = useNotebook();
  const [params] = useSearchParams();
  const path = `/seasons/${event.season}/races/${event.event_id}`;
  const saved = plans.find(
    (p) => p.id === params.get('strategy') && p.path === path && p.digest === event.digest,
  );
  const [driver, setDriver] = useState(saved?.driver ?? results[0]?.driver_code ?? '');
  const [manual, setManual] = useState(saved?.manual ?? 90);
  const [useObserved, setUseObserved] = useState(saved?.useObserved ?? true);
  const [loss, setLoss] = useState(saved?.loss ?? 22);
  const [tires, setTires] = useState(saved?.tires ?? defaults);
  const [a, setA] = useState(
    saved?.a ?? [
      { start: 1, compound: 'MEDIUM' },
      { start: Math.max(2, Math.round(distance * 0.45)), compound: 'HARD' },
    ],
  );
  const [b, setB] = useState(
    saved?.b ?? [
      { start: 1, compound: 'SOFT' },
      { start: Math.max(2, Math.round(distance * 0.3)), compound: 'MEDIUM' },
      { start: Math.max(3, Math.round(distance * 0.65)), compound: 'HARD' },
    ],
  );
  const [cursor, setCursor] = useState(distance);

  const [message, setMessage] = useState(
    saved
      ? 'Restored ' + saved.label
      : params.has('strategy')
        ? 'Saved strategy unavailable for this snapshot. Using defaults.'
        : '',
  );

  function savePlan() {
    const label = `${event.season} ${event.event_name} · ${driver} · L${a[1].start} vs L${b[1].start}/${b[2].start} · ${loss}s`;
    const item = {
      id: crypto.randomUUID(),
      path,
      digest: event.digest,
      label,
      driver,
      manual,
      useObserved,
      loss,
      tires,
      a,
      b,
    };
    setMessage(update({ plans: [item, ...plans] }) ? 'Saved to Research' : 'Storage unavailable');
  }
  function restore(p) {
    setDriver(p.driver);
    setManual(p.manual);
    setUseObserved(p.useObserved);
    setLoss(p.loss);
    setTires(p.tires);
    setA(p.a);
    setB(p.b);
    setMessage('Restored ' + p.label);
  }
  const observed = baseline(laps, driver),
    base = useObserved && observed.seconds !== null ? observed.seconds : manual;
  let models, error;
  try {
    models = [a, b].map((stints) => simulate({ distance, base, loss, stints, compounds: tires }));
  } catch (e) {
    error = e.message;
  }
  const delta = models?.[1].rows.map((r, i) => r.total - models[0].rows[i].total);
  const extent = delta ? Math.max(1, ...delta.map(Math.abs)) : 1;
  const x = (i) => 30 + (i * 680) / Math.max(1, distance - 1),
    y = (v) => 100 - (v / extent) * 75;
  function editor(label, stints, update) {
    return (
      <div className="sl-panel">
        <h3>{label}</h3>
        {stints.map((s, i) => (
          <div className="sl-stint" key={i}>
            <label>
              Stint {i + 1} start lap
              <input
                type="number"
                min={i === 0 ? 1 : 2}
                max={distance}
                disabled={i === 0}
                value={s.start}
                onChange={(e) =>
                  update((old) =>
                    old.map((v, j) => (i === j ? { ...v, start: Number(e.target.value) } : v)),
                  )
                }
              />
            </label>
            <label>
              Compound
              <select
                value={s.compound}
                onChange={(e) =>
                  update((old) => old.map((v, j) => (i === j ? { ...v, compound: e.target.value } : v)))
                }
              >
                {Object.keys(tires).map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </select>
            </label>
          </div>
        ))}
      </div>
    );
  }
  return (
    <section className="sl-root">
      <p className="eyebrow">Simulation / Pit wall</p>
      <h2>Strategy laboratory</h2>
      <p>
        Hypothetical scenarios over {distance} observed laps. No traffic, fuel, safety car, weather or
        regulatory constraints modeled. Pit loss applies at the start of a new stint.
      </p>
      <div className="lab-tools">
        <button disabled={!!error} onClick={savePlan}>
          Save strategy
        </button>
        {plans
          .filter((p) => p.path === path && p.digest === event.digest)
          .map((p) => (
            <button key={p.id} onClick={() => restore(p)}>
              Restore · {p.label}
            </button>
          ))}
        <span role="status">{message}</span>
      </div>
      <div className="sl-grid">
        <label>
          Reference driver
          <select value={driver} onChange={(e) => setDriver(e.target.value)}>
            {results.map((r) => (
              <option key={r.driver_code}>{r.driver_code}</option>
            ))}
          </select>
        </label>
        <label>
          <span>Use observed median reference</span>
          <input
            type="checkbox"
            checked={useObserved}
            onChange={(e) => setUseObserved(e.target.checked)}
          />
          <small>{observed.count} laps with explicit non-pit flags</small>
        </label>
        <label>
          Manual baseline (s)
          <input
            type="number"
            min="1"
            step="0.1"
            value={manual}
            onChange={(e) => setManual(Number(e.target.value))}
          />
        </label>
        <label>
          Pit loss (s)
          <input
            type="range"
            min="0"
            max="60"
            step="0.5"
            value={loss}
            onChange={(e) => setLoss(Number(e.target.value))}
          />
          <strong>{fmt(loss)}</strong>
        </label>
      </div>
      <p>
        Baseline: {fmt(base)} (
        {useObserved && observed.seconds !== null
          ? 'observed median used as modeling reference'
          : 'manual assumption'}
        ). Tire parameters below are illustrative assumptions, not fitted coefficients.
      </p>
      <div className="sl-grid">
        {Object.entries(tires).map(([c, v]) => (
          <div className="sl-panel" key={c}>
            <h3 style={{ borderLeft: `5px solid ${colors[c]}`, paddingLeft: 10 }}>{c}</h3>
            {[
              ['offset', 'Fresh tire offset (s)'],
              ['degradation', 'Loss per tire-age lap (s)'],
            ].map(([key, label]) => (
              <label key={key}>
                {label}
                <input
                  type="number"
                  step="0.01"
                  min={key === 'degradation' ? 0 : undefined}
                  value={v[key]}
                  onChange={(e) =>
                    setTires((old) => ({ ...old, [c]: { ...old[c], [key]: Number(e.target.value) } }))
                  }
                />
              </label>
            ))}
          </div>
        ))}
      </div>
      <div className="sl-grid">
        {editor('Scenario A · One stop', a, setA)}
        {editor('Scenario B · Two stops', b, setB)}
      </div>
      {error ? (
        <p role="alert">{error}</p>
      ) : (
        <>
          <div className="sl-grid">
            {models.map((m, i) => (
              <div className="sl-panel" key={i}>
                <small>Scenario {i ? 'B' : 'A'} / modeled total</small>
                <strong className="sl-total">{fmt(m.total)}</strong>
                <div className="sl-timeline">
                  {m.rows.map((r) => (
                    <span
                      key={r.lap}
                      style={{ background: colors[r.compound] }}
                      title={`Lap ${r.lap}: ${r.compound}`}
                    />
                  ))}
                </div>
              </div>
            ))}
          </div>
          <PitWindows {...{ distance, base, loss, tires, a, b, setA, setB, models, laps, driver }} />
          <PitInstrument models={models} cursor={cursor} />
          <div className="sl-panel">
            <h3>Cumulative modeled difference · B minus A</h3>
            <svg
              viewBox="0 0 740 200"
              role="img"
              aria-label="Modeled cumulative time difference; positive means B slower"
            >
              <path d="M30 100H710" stroke="var(--border)" />
              <text x="30" y="17" fill="currentColor">
                +{extent.toFixed(1)}s
              </text>
              <text x="30" y="190" fill="currentColor">
                −{extent.toFixed(1)}s
              </text>
              <polyline
                className="sl-line"
                pathLength="1"
                points={delta.map((d, i) => `${x(i)},${y(d)}`).join(' ')}
                fill="none"
                stroke="var(--accent)"
                strokeWidth="2.5"
              />
              <path d={`M${x(cursor - 1)} 20V180`} stroke="currentColor" strokeDasharray="3 4" />
              <circle cx={x(cursor - 1)} cy={y(delta[cursor - 1])} r="5" fill="var(--accent)" />
            </svg>
            <label>
              Inspect lap {cursor}
              <input
                type="range"
                min="1"
                max={distance}
                value={cursor}
                onChange={(e) => setCursor(Number(e.target.value))}
              />
            </label>
            <strong>
              {fmt(Math.abs(delta[cursor - 1]))}{' '}
              {delta[cursor - 1] > 0
                ? 'slower for B'
                : delta[cursor - 1] < 0
                  ? 'faster for B'
                  : 'difference'}
            </strong>
          </div>
        </>
      )}
      <button
        type="button"
        onClick={() => {
          setTires(defaults);
          setLoss(22);
          setManual(90);
          setUseObserved(true);
        }}
      >
        Reset model assumptions
      </button>
    </section>
  );
}
export default function StrategyLab({ event, results, laps }) {
  const distance = laps.reduce(
    (m, l) => (Number.isInteger(l.lap_number) ? Math.max(m, l.lap_number) : m),
    0,
  );
  return distance >= 3 && distance <= 300 && results.length ? (
    <Lab
      event={event}
      key={`${event.event_id}-${distance}`}
      results={results}
      laps={laps}
      distance={distance}
    />
  ) : (
    <section className="sl-root">
      <h2>Strategy laboratory</h2>
      <p>Insufficient recorded race laps for this model.</p>
    </section>
  );
}
