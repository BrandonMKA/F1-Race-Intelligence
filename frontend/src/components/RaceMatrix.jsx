import { memo, useLayoutEffect, useMemo, useState, useRef } from 'react';
import { raceMatrix, paceBand } from '../utils/raceMatrix.mjs';
import { compoundColors } from '../utils/fieldReview.mjs';
import { clock } from '../utils/raceMetrics.mjs';
import { teamColor } from '../utils/replayCamera.mjs';
import './raceMatrix.css';

const scale = {
  quick: ['#00cdb0', '≤ −1 s'],
  fast: ['#258f89', 'Faster'],
  even: ['#52647c', '±0.25 s'],
  slow: ['#b86942', 'Slower'],
  late: ['#ffab58', '≥ +1 s'],
  pit: ['#c7abff', 'Pit in/out'],
  unknown: ['#8996a8', 'Uncertain'],
  missing: ['#202735', 'No row'],
};
function tire(cell) {
  const key = String(cell.compound).trim().toUpperCase();
  return Object.hasOwn(compoundColors, key) ? key : 'UNKNOWN';
}
const Strip = memo(function Strip({ driver, index, model, mode, active, select }) {
  return (
    <div className="matrix-strip">
      <span style={{ '--team': teamColor(driver.constructor_name) }}>{driver.driver_code}</span>
      {Array.from({ length: model.count }, (_, i) => {
        const lap = i + 1,
          cell = driver.cells.get(lap),
          band = paceBand(cell, model.reference.get(lap), model.strict);
        const color = mode === 'Pace' || !cell ? scale[band][0] : compoundColors[tire(cell)];
        return (
          <button
            type="button"
            key={lap}
            style={{ backgroundColor: color }}
            tabIndex={active === lap ? 0 : -1}
            aria-label={driver.driver_code + ' lap ' + lap}
            aria-pressed={active === lap}
            onClick={() => select({ index, lap })}
            onFocus={() => select({ index, lap })}
          />
        );
      })}
    </div>
  );
});
export default function RaceMatrix({ metrics, inspect }) {
  const [strict, setStrict] = useState(false);
  const clean = useMemo(() => raceMatrix(metrics), [metrics]);
  const all = useMemo(() => raceMatrix(metrics, false), [metrics]);
  const model = strict ? clean : all;
  const [mode, setMode] = useState('Pace');
  const [{ index, lap }, select] = useState(() => model.best ?? { index: 0, lap: 1 });
  const grid = useRef(null);
  useLayoutEffect(() => {
    const el = grid.current;
    const active = el?.querySelector('[aria-pressed=true]');
    if (active)
      el.scrollLeft =
        active.getBoundingClientRect().left - el.getBoundingClientRect().left - el.clientWidth / 2;
  }, []);
  if (!model.count) return null;
  const driver = model.drivers[index],
    cell = driver.cells.get(lap),
    ref = model.reference.get(lap);
  const band = paceBand(cell, ref, model.strict);
  const delta = ['missing', 'pit', 'unknown'].includes(band) ? null : cell.lap_time_ms - ref;
  const move = (r, l) => {
    const target = grid.current.querySelectorAll('.matrix-strip')[r]?.querySelectorAll('button')[l - 1];
    target?.focus({ preventScroll: true });
    target?.scrollIntoView({ block: 'nearest', inline: 'center', behavior: 'instant' });
  };
  const navigate = (e) => {
    const target = {
      ArrowUp: [index - 1, lap],
      ArrowDown: [index + 1, lap],
      ArrowRight: [index, lap + 1],
      ArrowLeft: [index, lap - 1],
      Home: [index, 1],
      End: [index, model.count],
    }[e.key];
    if (target) {
      e.preventDefault();
      move(...target);
    }
  };
  return (
    <section className="matrix">
      <header>
        <div>
          <small>RACE OVERVIEW / LAP BY LAP</small>
          <h2>Field pace</h2>
        </div>
        <div>
          {['Pace', 'Tires'].map((m) => (
            <button key={m} type="button" aria-pressed={mode === m} onClick={() => setMode(m)}>
              {m}
            </button>
          ))}
        </div>
      </header>
      <label className="matrix-filter">
        <input
          type="checkbox"
          checked={strict}
          disabled={!clean.reference.size}
          onChange={(e) => setStrict(e.target.checked)}
        />
        Confirmed non-pit laps only
      </label>
      <small className="matrix-base">
        {strict ? 'Filtered' : 'All timed laps'} · {model.reference.size}/{model.count} lap medians
      </small>
      <div className="matrix-readout" aria-live="polite">
        <strong>
          {driver.driver_code} · L{lap}
        </strong>
        <span>{clock(cell?.lap_time_ms)}</span>
        <span>
          {delta === null
            ? driver.cells.has(lap) && !cell
              ? 'Duplicate rows'
              : scale[band][1]
            : (delta > 0 ? '+' : '') + (delta / 1000).toFixed(3) + ' s vs median'}
        </span>
        <span>{cell ? tire(cell) : '—'}</span>
      </div>
      <div className="matrix-scroll" ref={grid} onKeyDown={navigate} style={{ '--laps': model.count }}>
        <div className="matrix-axis">
          <span>LAP</span>
          {Array.from({ length: model.count }, (_, i) => (
            <span key={i}>{!i || (i + 1) % 5 === 0 ? i + 1 : ''}</span>
          ))}
        </div>
        {model.drivers.map((d, i) => (
          <Strip
            key={d.driver_code}
            driver={d}
            index={i}
            model={model}
            active={i === index ? lap : null}
            select={select}
            mode={mode}
          />
        ))}
      </div>
      <div className="matrix-key">
        {(mode === 'Pace'
          ? Object.values(scale)
          : [...model.tires.map((t) => [t.color, t.name]), scale.missing]
        ).map(([color, label]) => (
          <span key={label}>
            <i style={{ background: color }} />
            {label}
          </span>
        ))}
      </div>
      <p>
        Select a cell or use the arrow keys.{' '}
        {mode === 'Pace'
          ? 'Each median uses at least three times for the same lap number. The default includes pit laps and unknown pit status. Purple marks recorded pit laps. The filter requires both pit flags to be false.'
          : 'Colors show the recorded compound for each lap.'}{' '}
        Missing and duplicate rows stay blank.
      </p>
      <footer>
        {model.best && (
          <button type="button" onClick={() => move(model.best.index, model.best.lap)}>
            Fastest observed lap
          </button>
        )}
        <button type="button" disabled={!cell} onClick={() => inspect(driver.driver_code, lap)}>
          Explore {driver.driver_code} in Pace &amp; sectors ↗
        </button>
      </footer>
    </section>
  );
}
