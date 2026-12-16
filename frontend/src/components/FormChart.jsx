import { useState, useLayoutEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import { finishHistory } from '../utils/battle.mjs';
import { positionLabel } from '../utils/fieldReview.mjs';

export default function FormChart({ rows, team }) {
  const [selected, setSelected] = useState('');
  const [length, setLength] = useState(8);
  const races = finishHistory(rows).slice(-length);
  const current = races.find((r) => r.event_id === selected) ?? races.at(-1);
  const track = useRef(null);
  useLayoutEffect(() => {
    const el = track.current;
    const active = el?.querySelector('[aria-pressed=true]');
    if (active)
      el.scrollLeft +=
        active.getBoundingClientRect().left -
        el.getBoundingClientRect().left -
        el.clientWidth / 2 +
        active.clientWidth / 2;
  }, [length, current?.event_id]);
  if (!current) return null;
  const max = Math.max(2, ...races.flatMap((r) => [r.grid, r.finish]));
  const y = (n) => ((n - 1) / (max - 1)) * 78 + 10 + '%';
  return (
    <div className="form-chart">
      <div className="lab-line">
        <h3>Grid to finish</h3>
        <select
          aria-label="Recent race count"
          value={length}
          onChange={(e) => setLength(Number(e.target.value))}
        >
          {[8, 16, 24].map((n) => (
            <option value={n} key={n}>
              Last {n} races
            </option>
          ))}
        </select>
      </div>
      <p>
        Open circle · starting grid &nbsp; / &nbsp; Solid dot · finish.{' '}
        {team
          ? 'Best recorded grid and finish per race can belong to different cars.'
          : 'Higher marks indicate better positions.'}
      </p>
      <div className="form-plot">
        <div>
          <span>P1</span>
          <span>P{max}</span>
        </div>
        <div ref={track}>
          {races.map((r) => (
            <button
              type="button"
              key={r.event_id}
              aria-label={
                r.season +
                ' ' +
                r.event_name +
                ', grid ' +
                positionLabel(r.grid) +
                ', finish ' +
                positionLabel(r.finish)
              }
              aria-pressed={r === current}
              onClick={() => setSelected(r.event_id)}
              style={{
                '--ink':
                  !r.grid || !r.finish || r.finish === r.grid
                    ? 'var(--text-muted)'
                    : r.finish < r.grid
                      ? 'var(--timing)'
                      : 'var(--accent)',
              }}
            >
              {r.grid && r.finish && (
                <i
                  style={{
                    top: y(Math.min(r.grid, r.finish)),
                    height: (Math.abs(r.finish - r.grid) / (max - 1)) * 78 + '%',
                  }}
                />
              )}
              {r.grid && <b style={{ top: y(r.grid) }} />}
              {r.finish && <em style={{ top: y(r.finish) }} />}
              <small>R{r.round_number}</small>
            </button>
          ))}
        </div>
      </div>
      <div className="lab-line" aria-live="polite">
        <Link to={'/seasons/' + current.season + '/races/' + current.event_id}>
          {current.season} · {current.event_name} ↗
        </Link>
        <strong>
          {positionLabel(current.grid)} → {positionLabel(current.finish)}
        </strong>
      </div>
      <div className="form-entries">
        {current.entries.map((r) => (
          <span key={r.driver_code}>
            {r.driver_code} · {positionLabel(r.grid_position)} → {positionLabel(r.finish_position)} ·{' '}
            {r.constructor_name}
          </span>
        ))}
      </div>
    </div>
  );
}
