import { useState, useEffect, useMemo, useRef } from 'react';
import { Link } from 'react-router-dom';
import { getRaceSummary } from '../api/f1Api';
import { championshipArchive } from '../utils/championship.mjs';
import { standings, seasonSummary, battleSeries } from '../utils/battle.mjs';
import { teamColor } from '../utils/replayCamera.mjs';
import { seasonList } from '../utils/seasonStats.mjs';
import './seasonMotion.css';

const fmt = (n) => (n == null ? '—' : Number(n.toFixed(3)).toString());
function GapBars({ values, current, choose, label, scale }) {
  const container = useRef(null);
  useEffect(() => {
    const el = container.current,
      active = el.querySelector('[aria-pressed=true]');
    if (!active) return;
    const box = el.getBoundingClientRect(),
      col = active.getBoundingClientRect();
    if (col.left < box.left || col.right > box.right)
      el.scrollLeft += col.left - box.left - box.width / 2;
  }, [current, values.length]);

  const extent = scale ?? Math.max(1, ...values.map((v) => Math.abs(v.gap ?? 0)));
  const last = values.at(-1)?.round ?? 0;
  const byRound = new Map(values.map((v) => [v.round, v.gap]));
  return (
    <div ref={container} className="gap-scroll" data-margin={!!scale}>
      <div className="gap-bars" role="group" aria-label={label}>
        {Array.from({ length: last }, (_, i) => {
          const round = i + 1,
            gap = byRound.get(round);
          const text = 'Round ' + round + ' · ' + (gap == null ? 'Unavailable' : fmt(gap) + ' points');
          return (
            <button
              key={round}
              type="button"
              disabled={!byRound.has(round)}
              aria-pressed={current === round}
              aria-label={text}
              title={text}
              onClick={() => choose(round)}
            >
              {gap == null ? (
                <span>–</span>
              ) : (
                <i
                  style={{
                    height: Math.max(1.5, (Math.abs(gap) / extent) * (scale ? 76 : 38)) + '%',
                    ...(gap >= 0
                      ? { bottom: scale ? '16%' : '50%' }
                      : { top: '50%', background: 'var(--accent)' }),
                  }}
                />
              )}
              <small>{round}</small>
            </button>
          );
        })}
      </div>
    </div>
  );
}

export function StandingsReplay({ archive, history, mode, a, b, setA, setB }) {
  const frames = useMemo(() => standings(archive, mode), [archive, mode]);
  const [index, setIndex] = useState(frames.length - 1);
  const [playing, play] = useState(false);
  const [full, expand] = useState(false);
  useEffect(() => {
    if (!playing) return;
    if (index >= frames.length - 1) {
      play(false);
      return;
    }
    const timer = setTimeout(() => setIndex(index + 1), 1350);
    return () => clearTimeout(timer);
  }, [index, playing, frames.length]);
  if (!frames.length || !b) return null;
  const { round, rows, gap } = frames[index];
  const event = history.find((r) => Number(r.event.round_number) === round)?.event;
  const data = battleSeries(frames, a, b);
  const delta = data[index].gap;
  const seek = (i) => {
    play(false);
    setIndex(i);
  };
  const teams = new Map(
    history
      .filter((r) => r.event.round_number <= round)
      .sort((x, y) => x.event.round_number - y.event.round_number)
      .flatMap((r) => r.results.map((d) => [d.driver_code, d.constructor_name])),
  );
  const options = (other) =>
    archive[mode].map((r) => (
      <option key={r.key} value={r.key} disabled={r.key === other}>
        {r.name}
      </option>
    ));
  const height = full ? rows.length : Math.min(7, rows.length);
  return (
    <section className="season-motion">
      <div className="sm-head">
        <div>
          <small>ARCHIVED POINTS / R{String(round).padStart(2, '0')}</small>
          <h2>{event?.event_name}</h2>
        </div>
        {event && (
          <Link to={'/seasons/' + event.season + '/races/' + event.event_id}>Race Center ↗</Link>
        )}
      </div>
      <div className="sm-controls">
        <button
          type="button"
          onClick={() => {
            if (!playing && index === frames.length - 1) setIndex(0);
            play(!playing);
          }}
        >
          {playing ? 'Pause' : '▶ Play season'}
        </button>
        <input
          aria-label="Archived round"
          aria-valuetext={'Round ' + round}
          type="range"
          value={index}
          min="0"
          max={frames.length - 1}
          onChange={(e) => seek(Number(e.target.value))}
        />
        <strong>R{round}</strong>
      </div>
      <div className="sm-columns">
        <div>
          <h3>{gap === 0 ? 'Joint leaders' : gap == null ? 'Standings' : fmt(gap) + ' pt lead'}</h3>
          <div className="sm-order" style={{ height: height * 39 }}>
            {rows.map((r, i) => (
              <div
                key={r.key}
                aria-hidden={i >= height}
                style={{
                  transform: 'translateY(' + i * 39 + 'px)',
                  '--paint': teamColor(mode === 'teams' ? r.key : teams.get(r.key)),
                }}
              >
                <b>{r.rank}</b>
                <span title={r.name}>{mode === 'teams' ? r.name : r.key}</span>
                <div>
                  <i
                    style={{ width: (100 * Math.max(0, r.points)) / Math.max(1, rows[0].points) + '%' }}
                  />
                </div>
                <strong>{fmt(r.points)}</strong>
              </div>
            ))}
          </div>
          {rows.length > 7 && (
            <button type="button" aria-expanded={full} onClick={() => expand(!full)}>
              {full ? 'Show top seven' : 'Full standings'}
            </button>
          )}
        </div>
        <div>
          <h3>Points battle</h3>
          <div className="sm-pair">
            <select aria-label="Competitor A" value={a} onChange={(e) => setA(e.target.value)}>
              {options(b)}
            </select>
            <select aria-label="Competitor B" value={b} onChange={(e) => setB(e.target.value)}>
              {options(a)}
            </select>
          </div>
          <GapBars
            values={data}
            current={round}
            choose={(r) => seek(frames.findIndex((f) => f.round === r))}
            label="First rival minus second by round"
          />
          <strong>
            {delta == null
              ? 'Both rivals need a recorded entry'
              : delta === 0
                ? 'Level on points'
                : (delta > 0 ? a : b) + ' ahead by ' + fmt(Math.abs(delta)) + ' pts'}
          </strong>
          <p>
            Above the line favors the first selection. Select a round to jump there. Dashes mark gaps in
            coverage.
          </p>
        </div>
      </div>
      <p>
        Race points only. Tied totals share rank. Playback skips missing rounds. Bars use the current
        leader as the scale.
      </p>
    </section>
  );
}

export function SeasonCompare({ events, season, history }) {
  const years = seasonList(events).filter((y) => String(y) !== season);
  const [other, setOther] = useState(String(years[0] ?? ''));
  const [mode, setMode] = useState('drivers');
  const [result, setResult] = useState(null);
  const [round, jump] = useState(1);
  useEffect(() => {
    if (!other) return;
    const controller = new AbortController();
    const { signal } = controller;
    (async () => {
      const list = [];
      for (const event of events.filter((e) => String(e.season) === other)) {
        if (signal.aborted) return;
        list.push(await getRaceSummary(event.event_id, signal));
      }
      if (!signal.aborted) setResult({ other, archive: championshipArchive(list, other) });
    })().catch(() => {
      if (!signal.aborted) setResult({ other, error: true });
    });
    return () => controller.abort();
  }, [events, other]);
  const local = useMemo(() => {
    try {
      return championshipArchive(history, season);
    } catch {
      return null;
    }
  }, [history, season]);
  const pair =
    local && result?.other === other && result.archive
      ? [local, result.archive].map((ar) => standings(ar, mode))
      : [];
  const scale = Math.max(1, ...pair.flatMap((frames) => frames.map((f) => f.gap ?? 0)));
  if (!years.length) return <p>Another archived season is required.</p>;
  return (
    <section className="season-motion">
      <div className="sm-head">
        <h2>
          {season} vs.{' '}
          <select
            aria-label="Comparison season"
            value={other}
            onChange={(e) => {
              setOther(e.target.value);
              jump(1);
            }}
          >
            {years.map((y) => (
              <option key={y}>{y}</option>
            ))}
          </select>
        </h2>
        <div className="sm-pair">
          {['drivers', 'teams'].map((m) => (
            <button type="button" key={m} aria-pressed={mode === m} onClick={() => setMode(m)}>
              {m === 'teams' ? 'Constructors' : 'Drivers'}
            </button>
          ))}
        </div>
      </div>
      <p>
        Compare the points separating first and second after each archived round. Choose a column to
        inspect both seasons at the same round number.
      </p>
      {result?.other !== other ? (
        <p role="status">Loading archived classifications…</p>
      ) : !local || result.error ? (
        <p role="alert">Comparison unavailable for incomplete classifications.</p>
      ) : (
        <div className="sm-columns">
          {pair.map((frames, i) => {
            const frame = frames.find((f) => f.round === round);
            const stats = seasonSummary(frames);
            const year = i ? other : season;
            return (
              <div key={year}>
                <small>
                  {year} / {frames.length} RACES
                </small>
                <h3>
                  R{round} · {frame?.gap == null ? 'Gap unavailable' : fmt(frame.gap) + ' pt gap'}
                </h3>
                <GapBars
                  scale={scale}
                  values={frames}
                  current={round}
                  choose={jump}
                  label={year + ' leader margin'}
                />
                <strong>
                  {frame?.rows
                    .slice(0, 2)
                    .map((r) => r.name + ' · ' + fmt(r.points))
                    .join(' / ') || 'Round unavailable'}
                </strong>
                <dl>
                  {[
                    ['Different leaders incl. ties', stats.leaders],
                    ['Smallest gap', stats.close],
                    ['Last recorded gap', stats.last],
                  ].map(([label, value]) => (
                    <div key={label}>
                      <dt>{label}</dt>
                      <dd>{fmt(value)}</dd>
                    </div>
                  ))}
                </dl>
              </div>
            );
          })}
        </div>
      )}
      <p>
        Both charts share a scale of 0 to {fmt(scale)} points. Points exclude sprints and adjustments.
        Scoring rules, calendars and archive coverage can differ.
      </p>
    </section>
  );
}
