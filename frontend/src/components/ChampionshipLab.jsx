import { StandingsReplay } from './SeasonMotion';
import { useMemo, useState } from 'react';
import { archiveSeries, championshipArchive, projectPoints } from '../utils/championship.mjs';
import './championship.css';
const fmt = (v) => Number(v.toFixed(2)).toLocaleString();
const colors = ['#ff5963', '#38bdf8'];
function PointsChart({ series, extent, label }) {
  const values = series.flatMap((s) => s.values.map((p) => p.points).filter(Number.isFinite));
  const min = Math.min(0, ...values),
    max = Math.max(min + 1, ...values);
  const x = (r) => 48 + (r / Math.max(1, extent)) * 544;
  const y = (p) => 166 - ((p - min) / (max - min)) * 138;
  const path = (points) => {
    let start = true;
    return points
      .map((p) => {
        if (p.points === null) {
          start = true;
          return '';
        }
        const d = `${start ? 'M' : 'L'}${x(p.round)} ${y(p.points)}`;
        start = false;
        return d;
      })
      .join(' ');
  };
  return (
    <div className="champ-chart">
      <svg viewBox="0 0 620 205" role="img" aria-label={label}>
        {[0, 0.25, 0.5, 0.75, 1].map((f) => {
          const n = min + (max - min) * f;
          return (
            <g key={f}>
              <line x1="48" x2="592" y1={y(n)} y2={y(n)} stroke="var(--border)" />
              <text x="42" y={y(n) + 4} textAnchor="end">
                {fmt(n)}
              </text>
            </g>
          );
        })}
        {[...new Set([0, Math.ceil(extent / 2), extent])].map((r) => (
          <text key={r} x={x(r)} y="190" textAnchor="middle">
            {r}
          </text>
        ))}
        {series.map((s, i) => (
          <g key={s.key}>
            <path
              className="champ-trace"
              pathLength="1"
              d={path(s.values)}
              stroke={colors[i]}
              fill="none"
              strokeWidth="2.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
            {s.values
              .filter((p) => p.points !== null)
              .map((p) => (
                <circle key={p.round} cx={x(p.round)} cy={y(p.points)} r="3" fill={colors[i]}>
                  <title>
                    {s.key}: {fmt(p.points)} points at round {p.round}
                  </title>
                </circle>
              ))}
          </g>
        ))}
      </svg>
    </div>
  );
}
function Scenario({ archive, mode, history }) {
  const rows = archive[mode];
  const [first, setFirst] = useState(rows[0]?.key ?? '');
  const [second, setSecond] = useState(rows[1]?.key ?? '');
  const [rounds, setRounds] = useState(4),
    [awardA, setAwardA] = useState(18),
    [awardB, setAwardB] = useState(25),
    [cursor, setCursor] = useState(4);
  if (rows.length < 2) return <p role="status">At least two archived competitors are needed.</p>;
  const a = rows.find((r) => r.key === first),
    b = rows.find((r) => r.key === second);
  const model = projectPoints(a.points, b.points, rounds, awardA, awardB),
    step = model.steps[Math.min(cursor, rounds)];
  const control = (label, value, set, max, stepSize = 1) => (
    <label className="champ-control">
      <span>
        {label} <b>{value}</b>
      </span>
      <input
        type="range"
        min="0"
        max={max}
        step={stepSize}
        value={value}
        onChange={(e) => set(Number(e.target.value))}
      />
    </label>
  );
  const historical = [a, b].map((r) => ({ key: r.key, values: archiveSeries(archive, mode, r.key) }));
  const projected = [
    { key: a.key, values: model.steps.map((s) => ({ round: s.round, points: s.a })) },
    { key: b.key, values: model.steps.map((s) => ({ round: s.round, points: s.b })) },
  ];
  const outcome =
    model.delta === 0
      ? 'Equal projected points'
      : `${model.delta > 0 ? a.name : b.name} ahead by ${fmt(Math.abs(model.delta))} points`;
  return (
    <>
      <StandingsReplay
        archive={archive}
        mode={mode}
        history={history}
        a={first}
        b={second}
        setA={setFirst}
        setB={setSecond}
      />
      <div className="champ-grid">
        <section className="command-panel champ-panel">
          <p className="command-label">OBSERVED / ARCHIVE</p>
          <h3>Recorded points progression</h3>
          <p className="command-note">
            Cumulative archived race points; gaps indicate missing rounds or no prior recorded entry.
          </p>
          <PointsChart
            key={`${first}-${second}`}
            series={historical}
            extent={archive.lastRound}
            label="Cumulative archived points by round, gaps mark missing records"
          />
          <div className="champ-legend">
            {[a, b].map((r, i) => (
              <span key={r.key} style={{ color: colors[i] }}>
                {r.name}: {fmt(r.points)}
              </span>
            ))}
          </div>
        </section>
        <section className="command-panel champ-panel">
          <p className="command-label">HYPOTHETICAL / SCENARIO</p>
          <h3>What-if controls</h3>
          {control(
            'Additional hypothetical rounds',
            rounds,
            (v) => {
              setRounds(v);
              setCursor(v);
            },
            24,
          )}
          {control(a.key + ' points per round', awardA, setAwardA, 100, 0.5)}
          {control(b.key + ' points per round', awardB, setAwardB, 100, 0.5)}
          <p className="command-note">
            Starts after the last archived round, regardless of the playback slider. Points are hypothetical. No
            calendar, sprint or countback rules applied.
          </p>
          <button
            type="button"
            onClick={() => {
              setRounds(4);
              setAwardA(18);
              setAwardB(25);
              setCursor(4);
            }}
          >
            Reset scenario
          </button>
        </section>
      </div>
      <section className="command-panel champ-panel">
        <p className="command-label">PROJECTED / NOT A FORECAST</p>
        <h3>{outcome}</h3>
        <PointsChart
          series={projected}
          extent={rounds}
          label="Hypothetical cumulative points across additional rounds"
        />
        {control('Inspect additional round', Math.min(cursor, rounds), setCursor, rounds)}
        <div className="champ-metrics">
          {[
            [a, step.a, model.end.a],
            [b, step.b, model.end.b],
          ].map(([r, at, end], i) => (
            <article key={r.key}>
              <small style={{ color: colors[i] }}>{r.name}</small>
              <strong>{fmt(at)}</strong>
              <small>At selected round · Final scenario {fmt(end)}</small>
            </article>
          ))}
        </div>
        <details>
          <summary>View scenario data table</summary>
          <div className="table-wrapper">
            <table>
              <thead>
                <tr>
                  <th>Additional round</th>
                  <th>{a.name}</th>
                  <th>{b.name}</th>
                  <th>A − B</th>
                </tr>
              </thead>
              <tbody>
                {model.steps.map((s) => (
                  <tr key={s.round}>
                    <td>{s.round}</td>
                    <td>{fmt(s.a)}</td>
                    <td>{fmt(s.b)}</td>
                    <td>{fmt(s.a - s.b)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </section>
    </>
  );
}
export default function ChampionshipLab({ history, season }) {
  const [mode, setMode] = useState('drivers');
  const state = useMemo(() => {
    try {
      return { archive: championshipArchive(history, season) };
    } catch (error) {
      return { error: error.message };
    }
  }, [history, season]);
  if (state.error) return <p role="alert">Championship workspace unavailable: {state.error}</p>;
  const { archive } = state;
  return (
    <section className="champ-workspace">
      <div className="command-panel-heading">
        <div>
          <p className="command-label">SEASON INTELLIGENCE / POINTS SCENARIOS</p>
          <h2>Championship laboratory</h2>
        </div>
        <div className="command-tabs">
          {['drivers', 'teams'].map((m) => (
            <button key={m} type="button" aria-pressed={mode === m} onClick={() => setMode(m)}>
              {m === 'drivers' ? 'Drivers' : 'Constructors'}
            </button>
          ))}
        </div>
      </div>
      <p className="command-note">
        {archive.frames.length} archived race classifications through round {archive.lastRound}.{' '}
        {archive.missing.length
          ? `Missing rounds: ${archive.missing.join(', ')}. `
          : 'No internal round gaps. '}
        Unknown later rounds, sprint points, penalties and official adjustments are not included. These
        are not official standings or title clinch calculations.
      </p>
      <Scenario key={mode} history={history} archive={archive} mode={mode} />
    </section>
  );
}
