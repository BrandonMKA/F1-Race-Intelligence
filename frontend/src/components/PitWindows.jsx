import { useMemo, useState } from 'react';
import { pitWindow, stopDuel } from '../utils/strategy.mjs';

const fmt = (n) => n.toFixed(2) + ' s';
const stops = (c) => [c.first, c.second].filter(Boolean).join(' / ');
export default function PitWindows({
  distance,
  base,
  loss,
  tires,
  a,
  b,
  setA,
  setB,
  models,
  laps,
  driver,
}) {
  const [shift, setShift] = useState(-2),
    [gap, setGap] = useState(1);
  const plans = useMemo(
    () => [a, b].map((stints) => ({ distance, base, loss, stints, compounds: tires })),
    [distance, base, loss, tires, a, b],
  );
  const sensitivity = useMemo(
    () => [0.75, 1, 1.25].map((wear) => plans.map((p) => pitWindow(p, wear))),
    [plans],
  );
  const windows = sensitivity[1];
  const duel = stopDuel(plans[0], shift, gap);
  const observed = laps
    .filter((l) => l.driver_code === driver && l.compound && l.stint_number != null)
    .sort((x, y) => x.lap_number - y.lap_number);
  const starts = observed.filter(
    (r, i) =>
      !i || r.stint_number !== observed[i - 1].stint_number || r.compound !== observed[i - 1].compound,
  );
  return (
    <section className="lab-section">
      <small>Simulation / Pit windows</small>
      <h2>Where to stop</h2>
      <p>
        New stint start laps, with at least one lap per stint. Each bar shows the time penalty for a
        first stop. B optimizes its second stop for each bar. Teal marks options within one second of the
        minimum.
      </p>
      <div className="sl-grid">
        {windows.map(({ choices, best, near }, i) => {
          const max = Math.max(1, ...choices.map((c) => c.total - best.total));
          const apply = (c) =>
            [setA, setB][i]((old) =>
              old.map((s, j) => (j ? { ...s, start: j === 1 ? c.first : c.second } : s)),
            );
          return (
            <article className="sl-panel" key={i}>
              <h3>
                {i ? 'B · Two stops' : 'A · One stop'} · L{stops(best)}
              </h3>
              <div className="pit-bars">
                {choices.map((c) => (
                  <span
                    key={c.first}
                    title={`L${stops(c)} · +${fmt(c.total - best.total)}`}
                    style={{
                      height: 5 + (95 * (c.total - best.total)) / max + '%',
                      background: near.includes(c) ? 'var(--timing)' : 'var(--untimed)',
                    }}
                  />
                ))}
              </div>
              <label>
                First change · L{plans[i].stints[1].start}
                <input
                  type="range"
                  min="2"
                  max={choices.at(-1).first}
                  value={plans[i].stints[1].start}
                  onChange={(e) => apply(choices[Number(e.target.value) - 2])}
                />
              </label>
              <p>
                Within 1 s · L{near[0].first}–{near.at(-1).first} · Maximum penalty{' '}
                {fmt(max === 1 ? Math.max(...choices.map((c) => c.total - best.total)) : max)}
              </p>
              <button onClick={() => apply(best)}>
                Apply optimum · save {fmt(Math.max(0, models[i].total - best.total))}
              </button>
            </article>
          );
        })}
      </div>
      <p>
        Recorded stint starts for {driver} ·{' '}
        {starts.map((r) => `L${r.lap_number} ${r.compound}`).join(' / ') || 'Unavailable'}. First
        observed lap per stint or compound change. Gaps can hide changes.
      </p>
      <h3>Pit loss sensitivity · B minus A</h3>
      <div className="table-wrapper" tabIndex={0}>
        <table>
          <thead>
            <tr>
              <th>Wear</th>
              {[Math.max(0, loss - 5), loss, loss + 5].map((v, i) => (
                <th key={i}>{v}s per stop</th>
              ))}
              <th>Break-even loss</th>
            </tr>
          </thead>
          <tbody>
            {sensitivity.map(([one, two], i) => {
              const cross = one.best.total - two.best.total + loss;
              return (
                <tr key={i}>
                  <th>{75 + i * 25}%</th>
                  {[Math.max(0, loss - 5), loss, loss + 5].map((v, j) => (
                    <td key={j}>{fmt(v - cross)}</td>
                  ))}
                  <td>{cross < 0 ? 'A always faster' : fmt(cross)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p>
        Negative favors B. Each wear row scales all tire degradation rates and reoptimizes both
        strategies.
      </p>
      <div className="sl-panel">
        <h3>Undercut / overcut against A</h3>
        <label>
          Rival stops {Math.abs(shift)} laps {shift < 0 ? 'earlier' : shift > 0 ? 'later' : 'apart'}
          <input
            type="range"
            min="-8"
            max="8"
            value={shift}
            onChange={(e) => setShift(+e.target.value)}
          />
        </label>
        <label>
          Rival starts {gap.toFixed(1)} s behind
          <input
            type="range"
            min="0"
            max="15"
            step=".1"
            value={gap}
            onChange={(e) => setGap(+e.target.value)}
          />
        </label>
        <strong>
          {duel
            ? `After lap ${duel.lap} · rival ${fmt(Math.abs(duel.delta))} ${duel.delta < 0 ? 'ahead' : 'behind'}`
            : 'Rival stop outside race distance'}
        </strong>
        <p>Same compounds, pace and pit loss. Only the stop lap and initial gap differ.</p>
      </div>
      <h3>Modeled tire pace · seconds relative to fresh medium</h3>
      <WearLines distance={distance} tires={tires} />
      <div className="table-wrapper" tabIndex={0}>
        <table>
          <thead>
            <tr>
              <th>Age</th>
              {Object.keys(tires).map((c) => (
                <th key={c}>{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[0, 5, 10, 20, 30, 40]
              .filter((n) => n < distance)
              .map((n) => (
                <tr key={n}>
                  <th>{n} laps</th>
                  {Object.entries(tires).map(([c, t]) => (
                    <td key={c}>{fmt(t.offset + n * t.degradation - tires.MEDIUM.offset)}</td>
                  ))}
                </tr>
              ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function WearLines({ distance, tires }) {
  const end = distance - 1;
  const curves = Object.values(tires).map((t) => [
    t.offset - tires.MEDIUM.offset,
    t.offset - tires.MEDIUM.offset + t.degradation * end,
  ]);
  const low = Math.min(0, ...curves.flat()),
    high = Math.max(low + 1, ...curves.flat());
  const y = (value) => 155 - (132 * (value - low)) / (high - low);
  return (
    <svg
      className="trend"
      viewBox="0 0 720 190"
      role="img"
      aria-label="Linear modeled tire degradation by lap of tire age"
    >
      {[low, (high + low) / 2, high].map((value) => (
        <g key={value}>
          <path d={`M65 ${y(value)}H655`} stroke="var(--border)" />
          <text x="57" textAnchor="end" y={y(value) + 4}>
            {value.toFixed(2)}
          </text>
        </g>
      ))}
      {curves.map(([start, finish], i) => (
        <g key={i}>
          <path
            d={`M65 ${y(start)}L655 ${y(finish)}`}
            stroke={['#eb505b', '#da9d33', '#8495ae'][i]}
            strokeWidth="3"
            strokeDasharray={['none', '9 4', '3 4'][i]}
          />
          <text x="666" y={y(finish) + 4}>
            {Object.keys(tires)[i][0]}
          </text>
        </g>
      ))}
      <text x="65" y="180">
        Fresh
      </text>
      <text x="655" y="180" textAnchor="end">
        {end} laps
      </text>
    </svg>
  );
}
