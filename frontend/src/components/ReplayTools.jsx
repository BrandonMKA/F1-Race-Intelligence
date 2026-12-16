import { useMemo, useState } from 'react';
import { buildEvents } from '../utils/replayEvents.mjs';
import { formatLap } from '../utils/unifiedTiming.mjs';

const stamp = (t) => Math.floor(t / 60) + ':' + String(Math.floor(t % 60)).padStart(2, '0');
export default function ReplayTools({
  time,
  end,
  timing,
  laps,
  rows,
  focus,
  other,
  setOther,
  seek,
  screen,
}) {
  const [kind, setKind] = useState('pit');
  const all = useMemo(() => buildEvents(timing, laps), [timing, laps]);
  const events = useMemo(
    () =>
      all.filter(
        (e) =>
          e.time <= end &&
          ((!focus && !other) || e.code === focus || e.code === other) &&
          (kind === 'pit' ? e.kind.startsWith('pit') : e.kind === kind),
      ),
    [all, end, focus, other, kind],
  );
  const marks = useMemo(
    () =>
      events.map((e) => (
        <i
          key={e.id}
          style={{ left: (e.time / end) * 100 + '%' }}
          title={stamp(e.time) + ' ' + e.code + ' ' + e.label}
        />
      )),
    [events, end],
  );
  const next = events.find((e) => e.time > time + 0.01);
  const previous = events.findLast((e) => e.time < time - 0.01);
  const latest = Math.max(0, ...rows.map((r) => r.timing?.lap || 0));
  const leaders = rows.filter((r) => r.timing?.position === 1 && r.timing.lap === latest);
  return (
    <section className="replay-tools">
      <div className="lab-tools">
        <button onClick={screen}>Full screen</button>
        <select
          aria-label="Second highlighted driver"
          value={other === focus ? '' : other}
          onChange={(e) => setOther(e.target.value)}
        >
          <option value="">Second driver</option>
          {rows
            .filter((r) => r.code !== focus)
            .map((r) => (
              <option key={r.code}>{r.code}</option>
            ))}
        </select>
        <select aria-label="Timeline events" value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="pit">Pit flags</option>
          <option value="tire">Compound changes</option>
          <option value="position">Rank changes</option>
        </select>
        <button disabled={!previous} onClick={() => seek(previous.time)}>
          ← Previous
        </button>
        <button disabled={!next} onClick={() => seek(next.time)}>
          Next event →
        </button>
      </div>
      <div
        className="event-rail"
        onPointerDown={(e) => {
          const box = e.currentTarget.getBoundingClientRect();
          const t = ((e.clientX - box.left) / box.width) * end;
          const closest = events.reduce(
            (a, b) => (!a || Math.abs(t - b.time) < Math.abs(t - a.time) ? b : a),
            null,
          );
          seek(closest?.time ?? t);
        }}
      >
        {marks}
        <b style={{ left: (time / end) * 100 + '%' }} />
      </div>
      <p>
        {events.length} estimated events ·{' '}
        {next ? `Next ${stamp(next.time)} · ${next.code} · ${next.label}` : 'No later event'} · Latest
        completed lap P1 {leaders.length === 1 ? leaders[0].code + ' L' + latest : '—'}
      </p>
      <p>
        Focus the replay panel for shortcuts · Space plays or pauses · ← / → seek 10 s · F toggles full
        screen.
      </p>
      {rows
        .filter((r) => r.code === focus || r.code === other)
        .map((r) => {
          const lap = r.timing;
          return (
            <div className="lab-line" key={r.code}>
              <strong>
                {r.code} · {r.state}
              </strong>
              {lap ? (
                <>
                  <span>
                    L{lap.lap} · {formatLap(lap.duration)} ·{' '}
                    {lap.change == null
                      ? 'Rank change unknown'
                      : (lap.change > 0 ? '+' : '') + lap.change + ' places'}
                  </span>
                  <span>{lap.age != null ? 'Tire age ' + lap.age + ' laps' : 'Tire age unknown'}</span>
                  <span>{lap.sectors.map(formatLap).join(' / ')}</span>
                </>
              ) : (
                <span>No completed lap timing</span>
              )}
            </div>
          );
        })}
    </section>
  );
}
