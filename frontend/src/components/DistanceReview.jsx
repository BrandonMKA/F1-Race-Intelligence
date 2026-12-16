import { useMemo, useState } from 'react';
import { distanceReview, stintTrend } from '../utils/distanceReview.mjs';
import { clock } from '../utils/raceMetrics.mjs';

export function DistanceReview({ traces, onCursor }) {
  const result = useMemo(() => distanceReview(traces), [traces]);
  const [index, setIndex] = useState(0);
  if (!result)
    return (
      <p>
        Use two traces with speed observations beginning within one second and at least 50 continuous
        estimated metres.
      </p>
    );
  const { points, limit, start } = result;
  const current = points[index];
  return (
    <section className="lab-section">
      <small>Speed integral / Approximate distance</small>
      <h3>
        {traces[1].driver_code} minus {traces[0].driver_code}
      </h3>
      <p>
        Both distances start at zero at +{start.toFixed(3)} s. These estimates accumulate error and can
        correspond to different track positions. The first missing speed, stop, gap over one second or
        shorter trace limits the comparison.
      </p>
      <label>
        Estimated travel · {current.m.toFixed(0)} of {limit.toFixed(0)} m
        <input
          type="range"
          aria-label="Inspect estimated distance"
          min="0"
          max="200"
          value={index}
          onChange={(e) => setIndex(+e.target.value)}
        />
      </label>
      {['delta', 'speed'].map((key, i) => {
        const max = Math.max(0.01, ...points.map((p) => Math.abs(p[key])));
        const y = (v) => 80 - (v / max) * 58;
        return (
          <div key={key}>
            <strong>
              {i ? 'Speed difference' : 'Cumulative time difference'} · {current[key].toFixed(i ? 1 : 3)}{' '}
              {i ? 'km/h' : 's'}
            </strong>
            <svg
              className="trend"
              viewBox="0 0 720 155"
              role="img"
              aria-label={
                i
                  ? 'Speed difference by estimated distance'
                  : 'Elapsed time difference by estimated distance'
              }
            >
              <path d="M60 80H710" stroke="var(--text-muted)" />
              <text x="0" y="24">
                {max.toFixed(2)}
              </text>
              <text x="0" y="142">
                −{max.toFixed(2)}
              </text>
              <polyline
                fill="none"
                stroke="var(--timing)"
                strokeWidth="3"
                points={points.map((p, j) => [60 + j * 3.25, y(p[key])].join(',')).join(' ')}
              />
              <path
                d={`M${60 + index * 3.25} 10V148`}
                stroke="var(--text-muted)"
                strokeDasharray="4 4"
              />
              <circle cx={60 + index * 3.25} cy={y(current[key])} r="5" fill="var(--accent)" />
            </svg>
          </div>
        );
      })}
      <div className="lab-tools">
        {[current.a, current.b].map((p, i) => (
          <button key={i} onClick={() => onCursor(p.t)}>
            Set clock to {traces[i].driver_code} · {p.t.toFixed(3)} s
          </button>
        ))}
      </div>
    </section>
  );
}

export function StintReview({ laps, codes, lap }) {
  return (
    <section className="lab-section">
      <h3>Stint consistency · lap {lap}</h3>
      <p>
        Same recorded stint and compound. Requires four timed laps with both pit flags explicitly false.
        Linear pace trend includes fuel, traffic and interruptions. It cannot isolate tire degradation.
      </p>
      {codes.map((code) => {
        const result = stintTrend(laps, code, lap);
        if (!result) return <p key={code}>{code} · Insufficient comparable laps.</p>;
        return (
          <article key={code}>
            <strong>
              {code} · {result.compound} · {result.count} laps
            </strong>
            <p>
              Mean {clock(Math.round(result.mean))} · Standard deviation {result.spread.toFixed(3)} s ·
              Trend {result.slope.toFixed(3)} s/lap
            </p>
            <div className="form-strip">
              {result.rows.map((r) => (
                <div key={r.lap_number}>
                  <small>L{r.lap_number}</small>
                  <strong>{clock(r.lap_time_ms)}</strong>
                </div>
              ))}
            </div>
          </article>
        );
      })}
    </section>
  );
}
