import { DistanceReview, StintReview } from './DistanceReview';
import { useMemo, useState, useRef, useLayoutEffect } from 'react';
import { clock } from '../utils/raceMetrics.mjs';
import { brakeIntervals, inputRuns, lapTiming, sectorTrace } from '../utils/lapClock.mjs';
import { nearestSample } from '../utils/engineeringVisuals.mjs';
import { CarInstrument } from './EngineeringVisuals';
import EngineeringAnalysis from './EngineeringAnalysis';
import { analyze } from '../utils/engineeringAnalysis.mjs';
import './lapReview.css';

const channels = [
  ['speed', 'Speed', 'km/h', 400],
  ['throttle', 'Throttle', '%', 100],
  ['brake', 'Brake signal', 'raw', 100],
  ['n_gear', 'Gear', '', 8],
  ['rpm', 'Engine speed', 'rpm', 15000],
];
const phases = ['Brake', 'Full throttle', 'Partial throttle', 'Coast'];
const labels = ['Full lap', 'Sector 1', 'Sector 2', 'Sector 3'];
const seconds = (ms) => (ms == null ? '—' : (ms / 1000).toFixed(3));
const delta = (a, b) => (a == null || b == null ? '—' : (b > a ? '+' : '') + seconds(b - a));

function Splits({ timings, codes, lap, sector, choose, loaded }) {
  const canSplit = timings.every((t) => t.sectors);
  const values = (t) => [t.total, ...(t.sectors ?? [null, null, null])];
  return (
    <section className="split-review">
      <header>
        <h3>Lap {lap} · Archive timing</h3>
        <span>Seconds</span>
      </header>
      <div className="split-grid">
        <small>Driver</small>
        {labels.map((label, i) => (
          <button
            key={label}
            disabled={!loaded || (!canSplit && i > 0)}
            aria-pressed={sector === i}
            onClick={() => choose(i)}
          >
            {label}
          </button>
        ))}
        {timings.map((timing, i) => (
          <div className="split-row" key={codes[i]}>
            <strong>{codes[i]}</strong>
            {values(timing).map((v, j) => (
              <span className={sector === j ? 'current' : ''} key={j}>
                {seconds(v)}
              </span>
            ))}
          </div>
        ))}
        {codes.length === 2 && (
          <div className="split-row difference">
            <strong>
              {codes[1]} − {codes[0]}
            </strong>
            {values(timings[0]).map((v, i) => (
              <span key={i}>{delta(v, values(timings[1])[i])}</span>
            ))}
          </div>
        )}
      </div>
      {codes.length === 2 && <p>Negative values mean {codes[1]} was quicker.</p>}
      {timings.map(
        (t, i) =>
          t.issue && (
            <p key={codes[i]}>
              {codes[i]} · {t.issue}. Sector comparison unavailable.
            </p>
          ),
      )}
      {loaded && canSplit && (
        <p>Choose a sector to compare elapsed time from each driver’s sector start.</p>
      )}
    </section>
  );
}

function chartTime(e, duration) {
  const matrix = e.currentTarget.getScreenCTM();
  if (!matrix) return 0;
  const point = new DOMPoint(e.clientX, e.clientY).matrixTransform(matrix.inverse());
  return Math.max(0, Math.min(duration, ((point.x - 48) / 688) * duration));
}

function Trace({ records, field, cursor, duration, onCursor, zoom = 1, scroll }) {
  const viewport = useRef(null);
  useLayoutEffect(() => {
    const node = viewport.current;
    node.scrollLeft = scroll.current;
  }, [scroll, zoom]);
  function sync(e) {
    const node = e.currentTarget;
    scroll.current = node.scrollLeft;
    for (const peer of node.closest('.tl-shell').querySelectorAll('.trace-scroll')) {
      if (peer !== node && Math.abs(peer.scrollLeft - node.scrollLeft) > 1)
        peer.scrollLeft = node.scrollLeft;
    }
  }
  const [key, label, unit, baseHigh] = field;
  const { high, paths } = useMemo(() => {
    const high = records.reduce(
      (max, r) => r.samples.reduce((m, p) => Math.max(m, p[key] ?? 0), max),
      baseHigh,
    );
    const paths = records.map((r) => {
      let previous = null;
      return r.samples
        .map((p) => {
          if (p[key] == null) {
            previous = null;
            return '';
          }
          const command = previous !== null && p.t - previous <= 1 ? 'L' : 'M';
          previous = p.t;
          const x = 48 + (p.t / duration) * 688;
          const y = 12 + ((high - p[key]) / high) * 120;
          return command === 'L' && ['brake', 'n_gear'].includes(key)
            ? `H${x}V${y}`
            : `${command}${x} ${y}`;
        })
        .join(' ');
    });
    return { high, paths };
  }, [records, key, baseHigh, duration]);
  const update = (e) => onCursor(chartTime(e, duration));
  const nearest = records.map((r) => (cursor <= r.duration ? nearestSample(r.samples, cursor) : null));
  return (
    <section className="tl-trace">
      <header>
        <h3>
          {label} {unit && `· ${unit}`}
        </h3>
        <div className="tl-values">
          {records.map((r, i) => (
            <strong key={r.driver_code} className={'signal-' + i}>
              {r.driver_code} {nearest[i]?.[key] ?? '—'}
            </strong>
          ))}
        </div>
      </header>
      <div className="trace-scroll" ref={viewport} onScroll={sync} tabIndex={zoom > 1 ? 0 : undefined}>
        <div style={{ width: zoom * 100 + '%' }}>
          <svg
            viewBox="0 0 750 158"
            role="img"
            aria-label={label + ' versus elapsed seconds'}
            onPointerMove={update}
            onPointerDown={update}
          >
            {[0, 1, 2].map((i) => (
              <g key={i}>
                <path d={`M48 ${12 + i * 60}H736`} stroke="var(--border)" />
                <text x="41" y={16 + i * 60} textAnchor="end">
                  {Math.round(high - (high * i) / 2)}
                </text>
              </g>
            ))}
            {[0, 0.25, 0.5, 0.75, 1].map((f) => (
              <text key={f} x={48 + 688 * f} y="152" textAnchor={f === 1 ? 'end' : 'middle'}>
                {(duration * f).toFixed(1)}s
              </text>
            ))}
            {paths.map((d, i) => (
              <path
                key={i}
                className={'signal-' + i}
                d={d}
                stroke="currentColor"
                strokeWidth="2"
                fill="none"
                vectorEffect="non-scaling-stroke"
              />
            ))}
            <path
              d={`M${48 + (cursor / duration) * 688} 10V132`}
              stroke="var(--text-muted)"
              strokeDasharray="3 3"
            />
            {nearest.map(
              (p, i) =>
                p?.[key] != null && (
                  <circle
                    key={i}
                    className={'signal-' + i}
                    cx={48 + (p.t / duration) * 688}
                    cy={12 + ((high - p[key]) / high) * 120}
                    r="4.5"
                    fill="currentColor"
                    stroke="var(--surface)"
                  />
                ),
            )}
          </svg>
        </div>
      </div>
    </section>
  );
}

function Inputs({ records, cursor, duration, onCursor }) {
  const summaries = useMemo(
    () =>
      records.map((r) => {
        const runs = inputRuns(r.samples);
        const braking = brakeIntervals(r.samples, runs);
        return { runs, braking, observed: analyze(r.samples).observed };
      }),
    [records],
  );
  const intervals = summaries
    .flatMap((summary, i) => summary.braking.map((r) => ({ ...r, code: records[i].driver_code })))
    .sort((a, b) => a.start - b.start);
  return (
    <section className="inputs-review">
      <h3>Driver inputs</h3>
      <div className="input-key">
        {phases.map((phase, i) => (
          <span key={phase}>
            <i className={'phase-' + i} />
            {phase}
          </span>
        ))}
      </div>
      {records.map((r, i) => {
        const { runs, braking, observed } = summaries[i];
        const next = braking.find((b) => b.start > cursor + 0.001) ?? braking[0];
        return (
          <article key={r.driver_code}>
            <header>
              <strong className={'signal-' + i}>{r.driver_code}</strong>
              <span>
                {r.samples.length} samples · {((observed / r.duration) * 100).toFixed(1)}% time coverage
              </span>
              <button disabled={!next} onClick={() => onCursor(next.start)}>
                Next brake · {r.driver_code} →
              </button>
            </header>
            <div
              className="input-lane"
              onPointerDown={(e) => {
                const rect = e.currentTarget.getBoundingClientRect();
                onCursor(((e.clientX - rect.left) / rect.width) * duration);
              }}
            >
              {runs.map((run) => (
                <i
                  key={run.start}
                  className={'phase-' + phases.indexOf(run.kind)}
                  title={`${run.kind} · ${run.start.toFixed(2)}–${run.end.toFixed(2)} s`}
                  style={{
                    left: (run.start / duration) * 100 + '%',
                    width: ((run.end - run.start) / duration) * 100 + '%',
                  }}
                />
              ))}
              <b style={{ left: (cursor / duration) * 100 + '%' }} />
            </div>
          </article>
        );
      })}
      <p>
        Brake takes priority. Full throttle starts at 95%. Coast means zero recorded throttle and brake.
        Blank intervals lack usable inputs. Coverage counts adjacent samples up to one second apart.
      </p>
      {intervals.length > 0 && (
        <details className="brake-register">
          <summary>Inspect braking intervals ({intervals.length})</summary>
          <p>
            Start times are relative to the selected view. Duration holds the last signal until the next
            sample. A partial interval lacks a recorded release or preceding zero. Speeds use active
            brake samples only.
          </p>
          <div className="table-wrapper">
            <table>
              <thead>
                <tr>
                  <th>Driver</th>
                  <th>Start</th>
                  <th>Duration</th>
                  <th>First km/h</th>
                  <th>Lowest km/h</th>
                  <th>Coverage</th>
                </tr>
              </thead>
              <tbody>
                {intervals.map((r) => (
                  <tr
                    key={r.code + '-' + r.start}
                    className={cursor >= r.start && cursor < r.end ? 'active-interval' : ''}
                  >
                    <td>{r.code}</td>
                    <td>
                      <button
                        aria-label={`Inspect ${r.code} braking at ${r.start.toFixed(3)} seconds`}
                        onClick={() => onCursor(r.start)}
                      >
                        {r.start.toFixed(3)} s
                      </button>
                    </td>
                    <td>{(r.end - r.start).toFixed(3)} s</td>
                    <td>{r.entry ?? '—'}</td>
                    <td>{r.minimum ?? '—'}</td>
                    <td>{r.bounded ? 'Both edges' : 'Partial'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </section>
  );
}

export default function LapReview({ laps, codes, lap, records }) {
  const [sector, setSector] = useState(0);
  const [cursor, setCursor] = useState(0);
  const [view, setView] = useState('Instruments');
  const [zoom, setZoom] = useState(1);
  const scroll = useRef(0);
  const [visible, setVisible] = useState(channels.slice(1).map((c) => c[0]));
  const timings = useMemo(
    () =>
      codes.map((code) =>
        lapTiming(
          laps,
          code,
          lap,
          records.find((r) => r.driver_code === code),
        ),
      ),
    [laps, codes, lap, records],
  );
  const traces = useMemo(
    () => records.map((r) => sectorTrace(r, timings[codes.indexOf(r.driver_code)], sector)),
    [records, timings, codes, sector],
  );
  const duration = Math.max(0, ...traces.map((r) => r.duration));
  if (!codes.length) return null;
  const shared = { records: traces, cursor, duration, onCursor: setCursor, zoom, scroll };
  return (
    <>
      <Splits
        timings={timings}
        codes={codes}
        lap={lap}
        loaded={records.length > 0}
        sector={sector}
        choose={(i) => {
          setSector(i);
          setCursor(0);
        }}
      />
      <details>
        <summary>Multi-lap pace and consistency</summary>
        <StintReview laps={laps} codes={codes} lap={lap} />
      </details>
      {!!records.length && (
        <>
          <div className="tl-cursor">
            <label>
              {labels[sector]} · {cursor.toFixed(2)} s elapsed
              <input
                aria-label="Inspect elapsed time"
                type="range"
                min="0"
                max={duration}
                step="0.01"
                value={cursor}
                onChange={(e) => setCursor(Number(e.target.value))}
              />
            </label>
          </div>
          <div className="lab-tools">
            <label>
              Chart width
              <select value={zoom} onChange={(e) => setZoom(+e.target.value)}>
                {[1, 2, 4].map((v) => (
                  <option key={v} value={v}>
                    {v}×
                  </option>
                ))}
              </select>
            </label>
          </div>
          <Trace {...shared} field={channels[0]} />
          <Inputs {...shared} />
          <nav className="review-tabs" aria-label="Telemetry detail">
            {['Instruments', 'Channels', 'Performance', 'Distance'].map((name) => (
              <button key={name} aria-pressed={view === name} onClick={() => setView(name)}>
                {name}
              </button>
            ))}
          </nav>
          {view === 'Instruments' && <CarInstrument records={traces} cursor={cursor} />}
          {view === 'Distance' && <DistanceReview key={sector} traces={traces} onCursor={setCursor} />}
          {view === 'Channels' && (
            <div className="tl-charts">
              <div className="lab-tools">
                {channels.slice(1).map(([key, label]) => (
                  <button
                    key={key}
                    aria-pressed={visible.includes(key)}
                    onClick={() =>
                      setVisible(
                        visible.includes(key) ? visible.filter((v) => v !== key) : [...visible, key],
                      )
                    }
                  >
                    {label}
                  </button>
                ))}
              </div>
              {channels
                .slice(1)
                .filter((c) => visible.includes(c[0]))
                .map((field) => (
                  <Trace key={field[0]} {...shared} field={field} />
                ))}
            </div>
          )}
          {view === 'Performance' && <EngineeringAnalysis records={traces} />}
          <details>
            <summary>Clock and sample checks</summary>
            {records.map((r) => (
              <p key={r.driver_code}>
                {r.driver_code} #{r.driver_number} · OpenF1 session {r.session_key} · Trace{' '}
                {clock(Math.round(r.duration * 1000))} · Archive{' '}
                {clock(timings[codes.indexOf(r.driver_code)].total)}
              </p>
            ))}
            <p>
              Elapsed clocks only. The nearest sample within 0.5 seconds supplies readouts. Lines break
              at missing values and gaps longer than one second. No absolute car timestamps are available
              for map alignment.
            </p>
          </details>
        </>
      )}
    </>
  );
}
