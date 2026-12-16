import { matchesEntry } from '../utils/lapClock.mjs';
import { recording } from '../api/deliveryCodec.mjs';
import { requireRecording } from '../api/capabilities.mjs';
import ReplayTools from './ReplayTools';
import { findPass, fitTrack } from '../utils/circuitProfiles.mjs';
import { useEffect, useMemo, useRef, useState } from 'react';
import { atTime, tracePath } from '../utils/circuit.mjs';
import { advanceClock, driverState, joinPoints, outcome } from '../utils/replayContinuity.mjs';
import './replay-continuity.css';
import './unified-replay.css';
import TireBadge from './TireBadge.jsx';
import ReplayEvents from './ReplayEvents.jsx';
import { teamColor, cameraBox } from '../utils/replayCamera.mjs';
import { buildTiming, timingAt, timingOrder, formatLap } from '../utils/unifiedTiming.mjs';

async function load(event, name, signal) {
  requireRecording(event, 'replay');
  const r = await fetch(`${import.meta.env.BASE_URL}telemetry-packed/${event.event_id}/${name}.pack`, {
    signal,
    cache: 'no-store',
  });
  if (!r.ok || !r.body || r.headers.get('content-type')?.includes('text/html'))
    throw Error('Full race data unavailable in this build');
  const v = await recording(r);
  if (v.event_id !== event.event_id || v.race_digest !== event.digest || v.schema_version !== 1 ||
      (event.entry_session_key !== undefined && v.session_key !== event.entry_session_key))
    throw Error('Stale circuit data');
  return v;
}
function validateManifest(m) {
  if (
    !Number.isFinite(m.duration) ||
    m.duration <= 0 ||
    m.duration > 21600 ||
    m.window !== 300 ||
    !Array.isArray(m.windows) ||
    !m.windows.length ||
    !Array.isArray(m.bounds) ||
    m.bounds.length !== 4 ||
    !m.bounds.every(Number.isFinite) ||
    !Array.isArray(m.drivers)
  )
    throw Error('Invalid or empty race manifest');
  if (
    m.windows.some(
      (w, i) =>
        w.index !== i ||
        w.offset !== i * m.window ||
        !Number.isFinite(w.duration) ||
        w.duration <= 0 ||
        w.duration > m.window ||
        !Array.isArray(w.ready) ||
        !Array.isArray(w.empty) ||
        !w.failed ||
        w.ready.some((c) => !m.drivers.includes(c)),
    )
  )
    throw Error('Invalid race windows');
  return m;
}
async function fetchWindow(event, manifest, index, signal, byCode) {
  const row = manifest.windows[index];
  const values = await Promise.allSettled(
    row.ready.map(async (code) => {
      const v = await load(event, `circuit-${index}-${code}`, signal);
      if (
        v.index !== index ||
        v.code !== code ||
        !matchesEntry(v, event, byCode.get(code)) ||
        v.start !== manifest.start ||
        v.session_key !== manifest.session_key ||
        v.offset !== row.offset ||
        v.duration !== row.duration
      )
        throw Error('Partition identity mismatch');
      const c = v.columns;
      if (
        !c ||
        !['t', 'x', 'y'].every((k) => Array.isArray(c[k]) && c[k].length === c.t.length) ||
        c.t.length > 20000
      )
        throw Error('Invalid coordinate columns');
      const points = c.t.map((t, i) => ({ t, x: c.x[i], y: c.y[i] }));
      if (
        points.some(
          (p, i) =>
            ![p.t, p.x, p.y].every(Number.isFinite) ||
            p.t < 0 ||
            p.t > row.duration ||
            (i > 0 && p.t <= points[i - 1].t),
        )
      )
        throw Error('Invalid coordinates');
      return { code, points };
    }),
  );
  return {
    index,
    offset: row.offset,
    traces: values.filter((v) => v.status === 'fulfilled').map((v) => v.value),
    failed: values.flatMap((v, i) => (v.status === 'rejected' ? [row.ready[i]] : [])),
  };
}
export default function FullCircuitReplay({ event, results = [], laps = [] }) {
  const [manifest, setManifest] = useState(null),
    [time, setTime] = useState(0),
    [playing, setPlaying] = useState(false),
    [speed, setSpeed] = useState(8),
    [windows, setWindows] = useState(new Map()),
    [outline, setOutline] = useState(null),
    [status, setStatus] = useState(''),
    [focus, setFocus] = useState(''),
    [camera, setCamera] = useState('overview');
  const panel = useRef(null);
  const [other, setOther] = useState('');
  const [expanded, setExpanded] = useState(false);
  async function screen() {
    if (document.fullscreenElement) {
      await document.exitFullscreen();
      return;
    }
    if (expanded) {
      setExpanded(false);
      return;
    }
    try {
      await panel.current.requestFullscreen();
    } catch {
      setExpanded(true);
    }
  }
  const cache = useRef(new Map()),
    opening = useRef(null);
  useEffect(() => () => opening.current?.abort(), []);
  const availableEnd = manifest
    ? Math.min(manifest.duration, manifest.windows.at(-1).offset + manifest.windows.at(-1).duration)
    : 0;
  const index = manifest ? Math.min(manifest.windows.length - 1, Math.floor(time / manifest.window)) : 0;
  const codes = useMemo(
    () =>
      [...new Set([...results.map((r) => r.driver_code), ...(manifest?.drivers ?? [])])].filter(Boolean),
    [results, manifest],
  );
  const byCode = useMemo(() => new Map(results.map((r) => [r.driver_code, r])), [results]);
  useEffect(() => {
    if (!manifest) return;
    const controller = new AbortController();
    const wanted = [index, index + 1, index - 1].filter((i) => i >= 0 && i < manifest.windows.length);
    for (const k of cache.current.keys()) if (!wanted.includes(k)) cache.current.delete(k);
    setWindows(new Map(cache.current));
    // Current section and adjacent sections load independently; neither resets the map.
    for (const i of wanted) {
      if (cache.current.has(i)) continue;
      fetchWindow(event, manifest, i, controller.signal, byCode)
        .then((w) => {
          if (controller.signal.aborted) return;
          cache.current.set(i, w);
          setWindows(new Map(cache.current));
          setOutline((old) => {
            if (old) return old;
            for (const tr of w.traces) {
              const pass = findPass(tr.points, manifest.bounds);
              if (pass) return pass;
            }
            return null;
          });
        })
        .catch(() => {
          if (!controller.signal.aborted) {
            cache.current.set(i, {
              index: i,
              offset: manifest.windows[i].offset,
              traces: [],
              failed: manifest.windows[i].ready,
            });
            setWindows(new Map(cache.current));
          }
        });
    }
    return () => controller.abort();
  }, [event, manifest, index, byCode]);
  const ready = useMemo(() => new Set(windows.keys()), [windows]);
  useEffect(() => {
    if (!playing || !manifest || !ready.has(index) || time >= availableEnd) return;
    let id, last;
    function tick(now) {
      if (last !== undefined)
        setTime((t) =>
          advanceClock(
            t,
            Math.min(0.1, (now - last) / 1000) * speed,
            availableEnd,
            manifest.window,
            ready,
          ),
        );
      last = now;
      id = requestAnimationFrame(tick);
    }
    id = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(id);
    // Clock updates do not restart the animation loop on every frame.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, manifest, index, ready, speed, availableEnd]);
  useEffect(() => {
    if (manifest && time >= availableEnd) setPlaying(false);
  }, [manifest, time, availableEnd]);
  async function open() {
    opening.current?.abort();
    const controller = new AbortController();
    opening.current = controller;
    setPlaying(false);
    setTime(0);
    setFocus('');
    setOther('');
    setCamera('overview');
    setManifest(null);
    cache.current = new Map();
    setWindows(new Map());
    setOutline(null);
    setStatus('Loading race…');
    try {
      const m = validateManifest(await load(event, 'circuit-manifest', controller.signal));
      if (!controller.signal.aborted) {
        setManifest(m);
        setStatus('');
      }
    } catch (e) {
      if (!controller.signal.aborted) setStatus(e.message);
    }
  }
  const joined = useMemo(
    () =>
      new Map(
        codes.map((code) => [
          code,
          joinPoints(
            [...windows.values()].sort((a, b) => a.index - b.index),
            code,
          ),
        ]),
      ),
    [codes, windows],
  );
  const b = manifest?.bounds;
  const project = useMemo(() => {
    if (outline) return fitTrack(outline, 760, 440).project;
    const scale = b ? Math.min(680 / Math.max(1, b[2] - b[0]), 360 / Math.max(1, b[3] - b[1])) : 1;
    return (p) => [380 + (p.x - (b[0] + b[2]) / 2) * scale, 220 - (p.y - (b[1] + b[3]) / 2) * scale];
  }, [b, outline]);
  const path = useMemo(() => (outline && b ? tracePath(outline, project) : ''), [outline, b, project]);
  const coverage = useMemo(
    () =>
      new Map(
        codes.map((code) => {
          const rows = manifest?.windows ?? [];
          const readyRows = rows.filter((w) => w.ready.includes(code));
          return [
            code,
            {
              first: readyRows[0]?.index ?? Infinity,
              last: readyRows.at(-1)?.index ?? -1,
              complete: Boolean(
                manifest &&
                availableEnd >= manifest.duration &&
                manifest.drivers.includes(code) &&
                !manifest.errors?.[code] &&
                !rows.some((w) => Object.hasOwn(w.failed, code)),
              ),
            },
          ];
        }),
      ),
    [codes, manifest, availableEnd],
  );
  const timing = useMemo(() => buildTiming(laps), [laps]);
  const current = windows.get(index);
  const rows = codes.map((code) => {
    const points = joined.get(code) ?? [],
      p = atTime(points, time),
      c = coverage.get(code),
      raw = byCode.get(code)?.status;
    const hasPast = c.first < index || (points.length > 0 && points[0].t <= time);
    const hasFuture = c.last > index || (points.length > 0 && points.at(-1).t > time);
    const state = driverState({
      status: raw,
      observed: Boolean(p),
      hasPast,
      hasFuture,
      complete: c.complete && !current?.failed.includes(code),
      atEnd: Boolean(manifest && time >= manifest.duration),
      loading: !current,
    });
    return {
      code,
      p,
      state,
      final: outcome(raw),
      raw,
      color: teamColor(byCode.get(code)?.constructor_name),
      timing: timingAt(timing.get(code), time),
    };
  });
  const focused = rows.find((r) => r.code === focus);
  const following = camera === 'follow' && Boolean(focused?.p);
  const viewBox = cameraBox(following ? project(focused.p) : null);
  const tower = rows.slice().sort(timingOrder);
  const slots = new Map(tower.map((r, slot) => [r.code, slot]));
  // Keep DOM order stable; only the visual slot changes.
  const stableRows = rows.slice().sort((a, b) => a.code.localeCompare(b.code));
  const completed = Math.max(0, ...rows.map((r) => r.timing?.lap ?? 0));
  const buffering =
    manifest &&
    (!current ||
      (playing &&
        index + 1 < manifest.windows.length &&
        !ready.has(index + 1) &&
        time >= (index + 1) * manifest.window - 0.1));
  const seek = (value) => {
    setPlaying(false);
    setTime(Math.max(0, Math.min(availableEnd, value)));
  };
  function play() {
    if (time >= availableEnd) {
      setTime(0);
      setPlaying(true);
    } else setPlaying((v) => !v);
  }
  function shortcut(e) {
    if (e.key === 'Escape') setExpanded(false);
    if (!manifest || e.target !== panel.current || e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.key === ' ') play();
    else if (e.key === 'ArrowLeft') seek(time - 10);
    else if (e.key === 'ArrowRight') seek(time + 10);
    else if (e.key.toLowerCase() === 'f') screen();
    else return;
    e.preventDefault();
  }
  return (
    <section
      ref={panel}
      aria-label="Race playback"
      tabIndex={0}
      onKeyDown={shortcut}
      className={'rp-shell cr-shell continuity-replay' + (expanded ? ' replay-expanded' : '')}
    >
      <p className="command-label">REPLAY / FULL RACE</p>
      <h2>Race replay</h2>
      <p>
        One playback clock for the circuit and timing tower. Lap timing is reconstructed from recorded
        lap durations; the map uses observed timestamps.
      </p>
      <button type="button" onClick={open}>
        {manifest ? 'Refresh available race data' : 'Load full race'}
      </button>
      {status && <p role="status">{status}</p>}
      {manifest && (
        <>
          <div className="unified-replay-header">
            <div>
              <p className="command-label">EST. COMPLETED LAPS</p>
              <strong>{completed || '—'}</strong>
            </div>
            <div>
              <p className="command-label">RACE CLOCK</p>
              <strong>
                {Math.floor(time / 60)}:{String(Math.floor(time % 60)).padStart(2, '0')}
              </strong>
            </div>
            <div>
              <p className="command-label">OBSERVED CARS</p>
              <strong>
                {rows.filter((r) => r.p).length}/{rows.length}
              </strong>
            </div>
          </div>
          <div className="cr-controls">
            <button type="button" onClick={() => seek(0)}>
              ↺ Restart
            </button>
            <button type="button" onClick={play}>
              {playing ? 'Pause' : 'Play'}
            </button>
            <label>
              Speed{' '}
              <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
                {[1, 2, 4, 8, 16, 32].map((v) => (
                  <option key={v} value={v}>
                    {v}×
                  </option>
                ))}
              </select>
            </label>
            <label className="cr-slider">
              Recorded elapsed {Math.floor(time / 60)}m {Math.floor(time % 60)}s /{' '}
              {Math.ceil(availableEnd / 60)}m
              <input
                type="range"
                min="0"
                max={availableEnd}
                step=".1"
                value={time}
                onChange={(e) => seek(Number(e.target.value))}
              />
            </label>
          </div>
          <ReplayTools
            {...{ time, timing, laps, rows, focus, other, setOther, seek, screen }}
            end={availableEnd}
          />
          <div className="continuity-grid unified-replay-grid">
            <div>
              <div className="replay-camera-controls">
                <div className="replay-camera-mode" role="group" aria-label="Map view">
                  <button
                    type="button"
                    aria-pressed={camera === 'overview'}
                    onClick={() => setCamera('overview')}
                  >
                    Track overview
                  </button>
                  <button
                    type="button"
                    aria-pressed={camera === 'follow'}
                    disabled={!focus}
                    onClick={() => setCamera('follow')}
                  >
                    Follow driver
                  </button>
                </div>
                <div className="replay-camera-mode" role="group" aria-label="Jump playback">
                  <button type="button" onClick={() => seek(time - 30)}>
                    −30s
                  </button>
                  <button type="button" onClick={() => seek(time + 30)}>
                    +30s
                  </button>
                </div>
              </div>
              <div className="replay-camera-caption">
                {camera === 'follow'
                  ? following
                    ? `FOLLOWING / ${focus}`
                    : focus
                      ? `LOCATION UNAVAILABLE / ${focus}`
                      : 'SELECT A DRIVER TO FOLLOW'
                  : 'CIRCUIT / OVERVIEW'}
                <span>Constructor colors · illustrative palette</span>
              </div>
              <div className="cr-map replay-camera-map">
                <svg
                  viewBox={viewBox}
                  role="img"
                  aria-label="Recorded driver trajectories on a continuous race clock"
                >
                  <defs>
                    <pattern id="continuity-grid" width="32" height="32" patternUnits="userSpaceOnUse">
                      <path d="M32 0H0V32" stroke="currentColor" opacity=".08" fill="none" />
                    </pattern>
                  </defs>
                  <rect width="760" height="440" fill="url(#continuity-grid)" />
                  {path && (
                    <>
                      <path
                        d={path}
                        stroke="currentColor"
                        opacity=".09"
                        strokeWidth="13"
                        fill="none"
                        strokeLinejoin="round"
                        strokeLinecap="round"
                      />
                      <path
                        d={path}
                        stroke="currentColor"
                        opacity=".45"
                        strokeWidth="3"
                        fill="none"
                        strokeLinejoin="round"
                        strokeLinecap="round"
                      />
                    </>
                  )}
                  {rows
                    .filter((r) => r.p)
                    .map(({ code, p, color }) => {
                      const [x, y] = project(p);
                      return (
                        <g
                          key={code}
                          opacity={(!focus && !other) || focus === code || other === code ? 1 : 0.25}
                        >
                          <circle
                            cx={x}
                            cy={y}
                            r={focus === code || other === code ? 12 : 8}
                            fill={color}
                            opacity={focus === code ? 0.35 : 0.18}
                          />
                          <circle
                            cx={x}
                            cy={y}
                            r="4.5"
                            fill={color}
                            stroke="currentColor"
                            strokeWidth=".6"
                          />
                          <text
                            x={x + 10}
                            y={y - 8}
                            fill={color}
                            fontSize="11"
                            fontWeight="700"
                            className="replay-map-label"
                          >
                            {code}
                          </text>
                        </g>
                      );
                    })}
                </svg>
                {buffering && (
                  <span className="continuity-buffer" role="status">
                    Buffering coordinates…
                  </span>
                )}
              </div>
              <p className="rp-note">
                {outline ? 'Observed reference pass.' : 'No continuous reference pass yet.'} Only
                interpolate between samples at most one second apart. Drivers without a valid location
                stay in the roster.
              </p>
              {availableEnd < manifest.duration && (
                <p role="status">Partial race archive. Refresh after acquisition completes.</p>
              )}
              {current?.failed.length > 0 && (
                <p role="status">{current.failed.length} driver partitions could not be loaded.</p>
              )}
              <ReplayEvents timing={timing} laps={laps} time={time} focus={focus} />
            </div>
            <aside className="continuity-roster unified-tower" aria-label="Timing tower">
              <p className="command-label">TIMING TOWER / ESTIMATED CLOCK ALIGNMENT</p>
              <div className="unified-tower-head">
                <span>Lap P</span>
                <span>Driver</span>
                <span>Lap</span>
                <span>Tire</span>
                <span>Last lap</span>
              </div>
              <div className="unified-tower-list sliding-tower" style={{ '--row-count': tower.length }}>
                {stableRows.map((r) => (
                  <div
                    key={r.code}
                    className="broadcast-tower-slot"
                    style={{
                      transform: `translate3d(0, ${slots.get(r.code) * 64}px, 0)`,
                      zIndex: focus === r.code ? 2 : 1,
                    }}
                  >
                    <button
                      type="button"
                      aria-pressed={focus === r.code}
                      className="unified-tower-row"
                      onClick={() => {
                        if (focus === r.code) {
                          setFocus('');
                          setCamera('overview');
                        } else {
                          if (other === r.code) setOther('');
                          setFocus(r.code);
                        }
                      }}
                    >
                      <span className="unified-rank">{r.timing?.position ?? '—'}</span>
                      <span className="unified-driver">
                        <i style={{ background: r.color }} />
                        <strong>{r.code}</strong>
                        <small className={r.state.includes('DNF') ? 'continuity-dnf' : ''}>
                          {r.state}
                        </small>
                      </span>
                      <span>{r.timing?.lap ?? '—'}</span>
                      <TireBadge compound={r.timing?.compound} lap={r.timing?.lap} />
                      <span>
                        {formatLap(r.timing?.duration)}
                        <small>Final: {r.final.label}</small>
                      </span>
                    </button>
                  </div>
                ))}
              </div>
              <p className="rp-note">
                Lap P is the archived position on each driver's last estimated completed lap, not an
                instantaneous race rank. Estimated completion times sum consecutive lap durations from
                the replay start; offsets, interruptions and missing laps can make them inaccurate. Tire
                is the compound recorded on the last estimated completed lap; pit-stop changes are not
                instantaneous. Final classifications are archival, not live race-control messages.
              </p>
            </aside>
          </div>
        </>
      )}
    </section>
  );
}
