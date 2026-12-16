import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { getRaceSummary } from '../api/f1Api';
import { useNotebook } from '../hooks/useNotebook';
import { Notes } from '../components/Notebook';
import { update, download } from '../utils/notebook.mjs';
import {
  entries,
  report,
  measures,
  correlation,
  distribution,
  exportRows,
  group,
  fmt,
} from '../utils/research.mjs';

function Compare({ rows }) {
  const [params] = useSearchParams();
  const years = [...new Set(rows.map((r) => r.season))].sort((a, b) => a - b);
  const [filters, set] = useState({
    mode: params.get('mode') === 'team' ? 'team' : 'driver',
    a: params.get('a') || '',
    b: params.get('b') || '',
    from: years[0],
    to: years.at(-1),
    race: '',
    metric: 'finish',
  });
  const { mode, a, b, from, to, race, metric } = filters;
  const [notice, message] = useState('');
  const { comparisons } = useNotebook();
  const patch = (v) => {
    set({ ...filters, ...v });
    message('');
  };
  const options = [
    ...group(
      rows.filter((r) => r[mode]),
      (r) => r[mode],
    ),
  ]
    .map(([id, list]) => ({
      id,
      name: (mode === 'team' ? list[0].constructor_name : list[0].full_name) || id,
      count: list.length,
    }))
    .sort((x, y) => y.count - x.count || x.name.localeCompare(y.name));
  const first = options.find((o) => o.id === a) ?? options[0];
  const second = options.find((o) => o.id === b && o !== first) ?? options.find((o) => o !== first);
  if (!second) return <p>Two named competitors are required.</p>;
  const selection = rows.filter(
    (r) => r.season >= from && r.season <= to && (!race || r.event_name === race),
  );
  const series = [first, second].map((o) => {
    const list = selection.filter((r) => r[mode] === o.id);
    const pairs = list.filter((r) => r.grid_position > 0 && r.finish_position > 0);
    return {
      ...o,
      list,
      summary: report(list),
      bins: distribution(list),
      pairs,
      coefficient: correlation(pairs.map((r) => [r.grid_position, r.finish_position])),
    };
  });
  const periods = years.filter((y) => y >= from && y <= to);
  const trend = series.map((o) =>
    periods.map((y) => report(o.list.filter((r) => r.season === y))[metric]),
  );
  const values = trend.flat().filter(Number.isFinite);
  const lo = Math.min(0, ...values),
    hi = Math.max(1, ...values);
  const x = (i) => (periods.length === 1 ? 360 : 55 + (610 * i) / (periods.length - 1));
  const y = (v) => 172 - (150 * (v - lo)) / (hi - lo);
  const title =
    first.name +
    ' / ' +
    second.name +
    ' · ' +
    from +
    '–' +
    to +
    ' · ' +
    measures[metric] +
    (race ? ' · ' + race : '');
  function save() {
    const next = { title, filters: { ...filters, a: first.id, b: second.id } };
    message(
      update({ comparisons: [next, ...comparisons.filter((c) => c.title !== title)] })
        ? 'Comparison saved'
        : 'Storage unavailable',
    );
  }
  const metricName = measures[metric];
  const axes = Math.max(
    2,
    ...series.flatMap((o) => o.pairs.flatMap((r) => [r.grid_position, r.finish_position])),
  );
  const byName = [...options].sort((u, v) => u.name.localeCompare(v.name));
  return (
    <>
      <section className="lab-section">
        <small>Cross-season analysis</small>
        <h2>Compare the field</h2>
        <div className="lab-tools">
          <label>
            Compare
            <select
              aria-label="Compare"
              value={mode}
              onChange={(e) => patch({ mode: e.target.value, a: '', b: '' })}
            >
              <option value="driver">Drivers</option>
              <option value="team">Constructors</option>
            </select>
          </label>
          {series.map((s, i) => (
            <label key={i}>
              Selection {i ? 'B' : 'A'}
              <select value={s.id} onChange={(e) => patch({ [i ? 'b' : 'a']: e.target.value })}>
                {byName
                  .filter((o) => o.id !== series[1 - i].id)
                  .map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.name}
                    </option>
                  ))}
              </select>
            </label>
          ))}
          {['from', 'to'].map((k) => (
            <label key={k}>
              {k === 'from' ? 'First year' : 'Last year'}
              <select value={filters[k]} onChange={(e) => patch({ [k]: +e.target.value })}>
                {years.map((year) => (
                  <option key={year} disabled={k === 'from' ? year > to : year < from}>
                    {year}
                  </option>
                ))}
              </select>
            </label>
          ))}
          <label>
            Grand Prix
            <select value={race} onChange={(e) => patch({ race: e.target.value })}>
              <option value="">All events</option>
              {[...new Set(rows.map((r) => r.event_name))].sort().map((name) => (
                <option key={name}>{name}</option>
              ))}
            </select>
          </label>
          <label>
            Metric
            <select
              aria-label="Metric"
              value={metric}
              onChange={(e) => patch({ metric: e.target.value })}
            >
              {Object.entries(measures).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="lab-columns">
          {series.map((o, i) => (
            <article className={'study study-' + i} key={o.id}>
              <strong>{o.name}</strong>
              <h2>{fmt(o.summary[metric])}</h2>
              <span>
                {metricName} · {o.list.length} entries
              </span>
            </article>
          ))}
        </div>
        {values.length ? (
          <svg
            className="trend"
            viewBox="0 0 720 206"
            role="img"
            aria-label={metricName + ' by season, exact values below'}
          >
            {[lo, (lo + hi) / 2, hi].map((v) => (
              <g key={v}>
                <path stroke="var(--border)" d={`M55 ${y(v)}H665`} />
                <text x="48" textAnchor="end" y={y(v) + 4}>
                  {fmt(v)}
                </text>
              </g>
            ))}
            {periods.map((year, i) => (
              <text key={year} x={x(i)} y="197" textAnchor="middle">
                {year}
              </text>
            ))}
            {trend.map((points, j) => (
              <g className={'study-' + j} key={j}>
                {points.map(
                  (v, i) =>
                    v !== null && (
                      <g key={i}>
                        {i > 0 && points[i - 1] != null && periods[i] - periods[i - 1] === 1 && (
                          <path
                            d={`M${x(i - 1)} ${y(points[i - 1])}L${x(i)} ${y(v)}`}
                            stroke="var(--series)"
                            strokeWidth="3"
                            strokeDasharray={j ? '8 4' : undefined}
                          />
                        )}
                        <circle cx={x(i)} cy={y(v)} r={j ? 4 : 6} fill="var(--series)">
                          <title>
                            {series[j].name} · {periods[i]} · {fmt(v)}
                          </title>
                        </circle>
                      </g>
                    ),
                )}
              </g>
            ))}
          </svg>
        ) : (
          <p role="status">No usable values for this selection.</p>
        )}
        <details>
          <summary>Annual values and definitions</summary>
          {periods.map((year, i) => (
            <div className="lab-line" key={year}>
              <strong>{year}</strong>
              {series.map((s, j) => (
                <span key={j}>
                  {s.name} · {fmt(trend[j][i])}
                </span>
              ))}
            </div>
          ))}
          <p>
            Entries are car classifications. Wins and podiums use known positive finishes. Grid gain
            excludes pit lane and missing ranks. Deviation uses the population standard deviation. DNF
            share uses recognized finish and retirement statuses only. Best lap gap averages percentage
            differences from each race’s fastest observed lap. Names and event titles may cover different
            identities or layouts.
          </p>
        </details>
        <h3>Finishing distribution · grid versus finish</h3>
        <div className="lab-columns">
          {series.map((s, i) => (
            <article className={'study-' + i} key={i}>
              <strong>{s.name}</strong>
              <div className="lab-bars">
                {['Podium', '4–10', '11–15', '16+', 'Unknown'].map((label, j) => (
                  <div key={label}>
                    <span>{label}</span>
                    <i>
                      <b style={{ width: (s.bins[j] / Math.max(1, s.list.length)) * 100 + '%' }} />
                    </i>
                    <span>{s.bins[j]}</span>
                  </div>
                ))}
              </div>
              <svg
                className="trend"
                viewBox="0 0 360 180"
                role="img"
                aria-label={'Starting grid horizontally and finish vertically for ' + s.name}
              >
                <path
                  d="M25 10V154H337M25 10L337 154"
                  fill="none"
                  stroke="var(--text-muted)"
                  strokeDasharray="4 4"
                />
                <text x="0" y="15">
                  1
                </text>
                <text x="0" y="154">
                  {axes}
                </text>
                <text x="25" y="176">
                  Grid 1
                </text>
                <text x="305" y="176">
                  {axes}
                </text>
                {s.pairs.map((r) => (
                  <circle
                    key={r.event_id + r.driver_code}
                    cx={25 + (312 * (r.grid_position - 1)) / (axes - 1)}
                    cy={10 + (144 * (r.finish_position - 1)) / (axes - 1)}
                    r="4"
                    opacity=".55"
                    fill="var(--series)"
                  >
                    <title>
                      {r.season} {r.event_name} · {r.grid_position} → {r.finish_position}
                    </title>
                  </circle>
                ))}
              </svg>
              <p>
                Grid vs finish · Pearson r {fmt(s.coefficient)} · {s.pairs.length} pairs
              </p>
            </article>
          ))}
        </div>
        <div className="lab-tools">
          <button onClick={save}>Save comparison</button>
          <button
            onClick={() =>
              download('race-comparison.csv', exportRows(series.flatMap((s) => s.list)), 'text/csv')
            }
          >
            Export entries CSV
          </button>
          <span role="status">{notice}</span>
        </div>
        {comparisons.map((c) => (
          <div className="lab-line" key={c.title}>
            <button
              onClick={() => {
                set(c.filters);
                message('Comparison restored');
              }}
            >
              {c.title}
            </button>
            <button
              onClick={() => update({ comparisons: comparisons.filter((v) => v.title !== c.title) })}
            >
              Remove
            </button>
          </div>
        ))}
      </section>
    </>
  );
}

export default function ResearchPage({ events }) {
  const [state, setState] = useState({ done: 0, failed: 0 });
  useEffect(() => {
    const ctrl = new AbortController();
    async function load() {
      const summaries = [];
      let failed = 0;
      for (let i = 0; i < events.length; i += 6) {
        const batch = await Promise.allSettled(
          events.slice(i, i + 6).map((e) => getRaceSummary(e.event_id, ctrl.signal)),
        );
        if (ctrl.signal.aborted) return;
        for (const r of batch)
          if (r.status === 'fulfilled') summaries.push(r.value);
          else failed++;
        setState({ done: summaries.length + failed, failed });
      }
      setState({ done: events.length, failed, summaries });
    }
    load();
    return () => ctrl.abort();
  }, [events]);
  const rows = useMemo(() => entries(state.summaries ?? []), [state.summaries]);
  return (
    <div className="research-page">
      <header>
        <small>Archive / Research</small>
        <h1>Research workspace</h1>
        <p role="status">
          {state.done} / {events.length} summaries checked · {state.failed} unavailable
        </p>
      </header>
      {state.summaries && <Compare rows={rows} />}
      <Notes />
    </div>
  );
}
