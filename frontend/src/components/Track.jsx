import { useEffect, useMemo, useRef, useState } from 'react';
import { loadIndex, loadPasses } from '../api/trackData.mjs';
import { atTime } from '../utils/circuit.mjs';
import { fitTrack, pathInsights } from '../utils/circuitProfiles.mjs';

const home = { x: 0, y: 0, z: 1 };
const clamp = (x, min, max) => Math.max(min, Math.min(max, x));

function MapView({ primary, secondary, offset }) {
  const ref = useRef(null),
    drag = useRef(null);
  const [[width, height], resize] = useState([800, 500]);
  const [camera, setCamera] = useState(home);
  const [moving, setMoving] = useState(false);
  const [rotate, setRotate] = useState(true);
  const [sample, setSample] = useState(0);
  const [anchor, setAnchor] = useState(null);
  const { points } = primary;
  const point = points[sample];
  const [bends, setBends] = useState(false);
  const [playing, setPlaying] = useState(false);
  const insights = useMemo(() => pathInsights(points), [points]);
  const match = secondary && atTime(secondary.windowPoints, point.t);
  const turn = insights[sample].turn;
  useEffect(() => {
    if (!playing) return;
    if (sample === points.length - 1) {
      setPlaying(false);
      return;
    }
    const timer = setTimeout(
      () => setSample(sample + 1),
      (points[sample + 1].t - points[sample].t) * 250,
    );
    return () => clearTimeout(timer);
  }, [points, playing, sample]);
  useEffect(() => {
    let frame;
    const observer = new ResizeObserver(([entry]) => {
      const { width: w, height: h } = entry.contentRect;
      if (w && h) {
        cancelAnimationFrame(frame);
        frame = requestAnimationFrame(() => { resize([w,h]); setCamera(home); });
      }
    });
    observer.observe(ref.current);
    return () => { cancelAnimationFrame(frame); observer.disconnect(); };
  }, []);
  const { project, degrees } = useMemo(
    () => fitTrack(points.concat(secondary?.points ?? []), width, height, rotate),
    [points, secondary, width, height, rotate],
  );
  const paths = useMemo(
    () => [points, secondary?.points].map((trace) => trace?.map((p) => project(p).join(',')).join(' ')),
    [points, secondary, project],
  );
  const [cx, cy] = project(point);
  const { x, y, z } = camera;
  const pan = (x, y, z) =>
    setCamera({
      x: clamp(x, -width * z * 0.49, width * z * 0.49),
      y: clamp(y, -height * z * 0.49, height * z * 0.49),
      z,
    });
  function zoom(factor) {
    const next = clamp(z * factor, 1, 24);
    if (next === 1) setCamera(home);
    else pan((x * next) / z, (y * next) / z, next);
  }
  function keyboard(e) {
    const actions = {
      ArrowLeft: () => pan(x + 45, y, z),
      ArrowRight: () => pan(x - 45, y, z),
      ArrowUp: () => pan(x, y + 45, z),
      ArrowDown: () => pan(x, y - 45, z),
      '+': () => zoom(1.5),
      '=': () => zoom(1.5),
      '-': () => zoom(1 / 1.5),
      0: () => setCamera(home),
    };
    if (Object.hasOwn(actions, e.key)) {
      e.preventDefault();
      actions[e.key]();
    }
  }
  function start(e) {
    if (!e.isPrimary || e.button !== 0) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    drag.current = { left: e.clientX, top: e.clientY, x, y };
  }
  function move(e) {
    const d = drag.current;
    if (!d || !e.isPrimary) return;
    const dx = e.clientX - d.left,
      dy = e.clientY - d.top;
    if (Math.hypot(dx, dy) > 4 || d.moved) {
      d.moved = true;
      setMoving(true);
      pan(d.x + dx, d.y + dy, z);
    }
  }
  function finish(e) {
    if (!e.isPrimary || !drag.current) return;
    if (!drag.current.moved && e.type === 'pointerup') {
      setPlaying(false);
      const rect = ref.current.getBoundingClientRect();
      let nearest = Infinity;
      points.forEach((p, i) => {
        const [u, v] = project(p);
        const dist = Math.hypot(
          (u - width / 2) * z + width / 2 + x + rect.left - e.clientX,
          (v - height / 2) * z + height / 2 + y + rect.top - e.clientY,
        );
        if (dist < nearest) {
          nearest = dist;
          setSample(i);
        }
      });
    }
    drag.current = null;
    setMoving(false);
  }
  return (
    <div className="ti-map">
      <div className="ti-bar">
        <span>
          {degrees}° rotation · {z.toFixed(1)}×
        </span>
        <div>
          <button
            onClick={() => {
              setRotate(!rotate);
              setCamera(home);
            }}
          >
            {rotate ? 'Source orientation' : 'Auto rotate'}
          </button>
          <button disabled={z === 1} onClick={() => zoom(1 / 1.5)}>
            Zoom out
          </button>
          <button disabled={z === 24} onClick={() => zoom(1.5)}>
            Zoom in
          </button>
          <button onClick={() => setCamera(home)}>Reset</button>
        </div>
      </div>
      <svg
        ref={ref}
        tabIndex={0}
        role="group"
        aria-label="Recorded paths. Arrow keys pan, plus and minus zoom, zero resets."
        onKeyDown={keyboard}
        onPointerDown={start}
        onPointerMove={move}
        onPointerUp={finish}
        onPointerCancel={finish}
      >
        <g
          style={{
            transformOrigin: 'center',
            transform: `translate(${x}px,${y}px) scale(${z})`,
            transition: moving ? 'none' : undefined,
          }}
        >
          <g fill="none" strokeLinejoin="round" strokeLinecap="round">
            <polyline
              points={paths[0]}
              stroke="var(--rim)"
              strokeWidth="13"
              vectorEffect="non-scaling-stroke"
            />
            <polyline
              points={paths[0]}
              stroke="var(--road)"
              strokeWidth="10"
              vectorEffect="non-scaling-stroke"
            />
            <polyline
              points={paths[0]}
              stroke="var(--line)"
              strokeWidth="3"
              vectorEffect="non-scaling-stroke"
            />
            {bends &&
              points.map((p, i) => {
                const angle = insights[i].turn;
                if (angle === null || Math.abs(angle) < 15) return null;
                return (
                  <line
                    key={i}
                    x1={project(points[i - 1])[0]}
                    y1={project(points[i - 1])[1]}
                    x2={project(p)[0]}
                    y2={project(p)[1]}
                    stroke={Math.abs(angle) >= 45 ? '#f36155' : '#f5b347'}
                    strokeWidth="4"
                    vectorEffect="non-scaling-stroke"
                  />
                );
              })}
            {secondary && (
              <polyline
                points={paths[1]}
                stroke="var(--compare)"
                strokeDasharray="7 6"
                strokeWidth="3"
                vectorEffect="non-scaling-stroke"
              />
            )}
          </g>
          {anchor !== null && (
            <>
              <polyline
                points={points
                  .slice(Math.min(anchor, sample), Math.max(anchor, sample) + 1)
                  .map((p) => project(p).join(','))
                  .join(' ')}
                stroke="var(--text)"
                strokeWidth="4"
                fill="none"
                vectorEffect="non-scaling-stroke"
              />
              <circle
                cx={project(points[anchor])[0]}
                cy={project(points[anchor])[1]}
                r={6 / z}
                fill="var(--text)"
              />
            </>
          )}
          {match && (
            <circle
              cx={project(match)[0]}
              cy={project(match)[1]}
              r={6 / z}
              fill="var(--compare)"
              stroke="var(--road)"
              strokeWidth={3 / z}
            />
          )}
          <circle
            cx={cx}
            cy={cy}
            r={6 / z}
            stroke="var(--road)"
            strokeWidth={3 / z}
            fill="var(--line)"
          />
        </g>
      </svg>
      <div className="ti-scrub">
        <label>
          {primary.code} · Sample {sample + 1} / {points.length}
          <input
            type="range"
            aria-label="Inspect recorded sample"
            min="0"
            max={points.length - 1}
            value={sample}
            onChange={(e) => {
              setPlaying(false);
              setSample(+e.target.value);
            }}
          />
        </label>
        <button
          onClick={() => {
            if (sample === points.length - 1) setSample(0);
            setPlaying(!playing);
          }}
        >
          {playing ? 'Pause' : 'Play 4×'}
        </button>
        <button aria-pressed={bends} onClick={() => setBends(!bends)}>
          Bends
        </button>
        <button onClick={() => setAnchor(anchor === null ? sample : null)}>
          {anchor === null ? 'Mark sample' : 'Clear mark'}
        </button>
        <output>
          {anchor !== null && <strong>Δ {Math.abs(point.t - points[anchor].t).toFixed(2)} s · </strong>}+
          {(point.t - points[0].t).toFixed(2)} s · X {point.x} / Y {point.y}
        </output>
      </div>
      <div className="ti-inspector">
        <span>
          Session +{(offset + point.t).toFixed(2)} s · {Math.round(insights[sample].distance)} path units
        </span>
        {secondary && (
          <span>
            {secondary.code} ·{' '}
            {match
              ? `X ${Math.round(match.x)} / Y ${Math.round(match.y)} at shared time`
              : 'Location unavailable'}
          </span>
        )}
        {bends && (
          <span>
            Heading change {turn == null ? '—' : turn.toFixed(1) + '°'} · amber ≥15° · red ≥45° over ±4
            samples. Spacing varies with speed.
          </span>
        )}
      </div>
    </div>
  );
}

function Comparison({ passes, offset }) {
  const [code, setCode] = useState(passes[0].code);
  const [other, setOther] = useState('');
  const primary = passes.find((p) => p.code === code);
  const secondary = passes.find((p) => p.code === other);
  return (
    <>
      <MapView key={code} primary={primary} secondary={secondary} offset={offset} />
      <aside>
        <small>Observed paths</small>
        <label>
          Reference
          <select
            value={code}
            onChange={(e) => {
              setCode(e.target.value);
              if (e.target.value === other) setOther('');
            }}
          >
            {passes.map((p) => (
              <option key={p.code}>{p.code}</option>
            ))}
          </select>
        </label>
        <label>
          Compare
          <select aria-label="Compare" value={other} onChange={(e) => setOther(e.target.value)}>
            <option value="">Single driver</option>
            {passes
              .filter((p) => p !== primary)
              .map((p) => (
                <option key={p.code}>{p.code}</option>
              ))}
          </select>
        </label>
        <div className="ti-passes">
          <small>Traversal time</small>
          {[primary, secondary].filter(Boolean).map(({ code, points }) => (
            <div key={code}>
              <b>{code}</b>
              <strong>{(points.at(-1).t - points[0].t).toFixed(2)} s</strong>
            </div>
          ))}
        </div>
        <p>
          The second marker uses the same session clock, interpolating gaps up to 1 s. Each pass starts
          at a detected return point. Times cover different intervals and are unsuitable for lap deltas.
        </p>
        <p>
          Drag to pan. Mark a sample, then tap the path or scrub to measure elapsed time. X and Y use
          provider units.
        </p>
      </aside>
    </>
  );
}

export default function Track({ event }) {
  const [index, setIndex] = useState(null);
  const [selected, select] = useState(0);
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const w = index?.windows[selected];
  useEffect(() => {
    const ctrl = new AbortController();
    loadIndex(event, ctrl.signal)
      .then((result) => {
        if (!ctrl.signal.aborted) setIndex(result);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) setError(e.message);
      });
    return () => ctrl.abort();
  }, [event]);
  useEffect(() => {
    if (!w) return;
    const ctrl = new AbortController();
    loadPasses(event, index.manifest, w, ctrl.signal)
      .then((result) => {
        if (!ctrl.signal.aborted) setData(result);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) setError(e.message);
      });
    return () => ctrl.abort();
  }, [event, index, w]);
  return (
    <section className="ti-panel">
      <div className="ti-head">
        <strong>
          {event.event_name} / {event.season}
        </strong>
        {w && (
          <label>
            Race window{' '}
            <select
              value={selected}
              onChange={(e) => {
                select(+e.target.value);
                setData(null);
                setError('');
              }}
            >
              {index.windows.map((row, i) => (
                <option key={row.index} value={i}>
                  {row.offset / 60}–{Math.ceil((row.offset + row.duration) / 60)} min
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      {error || !data?.passes.length ? (
        <p role="status" className="ti-empty">
          {error ||
            (data
              ? 'No continuous circuit pass found. Try another race window.'
              : 'Checking recorded paths…')}
        </p>
      ) : (
        <div className="ti-body">
          <Comparison passes={data.passes} offset={w.offset} />
        </div>
      )}
      <footer>
        OpenF1 · Approximate paths, schematic width.{' '}
        {data &&
          `${data.passes.length} of ${w.ready.length} traces passed continuity checks · ${data.failed} unreadable.`}{' '}
        No verified corner, sector or telemetry alignment.
      </footer>
    </section>
  );
}
