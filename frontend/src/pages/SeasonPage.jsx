import { SeasonCompare } from '../components/SeasonMotion';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useEffect, useState } from 'react';
import { getRaceSummary } from '../api/f1Api';
import { archiveTotals, raceOrder, seasonList } from '../utils/seasonStats.mjs';
import './command.css';
import ChampionshipLab from '../components/ChampionshipLab';
import { SeasonForm } from '../components/FieldReview';
import { SeasonDiagram } from '../components/VisualDiagrams';
export default function SeasonPage({ events }) {
  const { season } = useParams();
  const navigate = useNavigate();
  const races = events.filter((e) => String(e.season) === season).sort(raceOrder);
  const [stats, setStats] = useState(null),
    [failure, setFailure] = useState(''),
    [tab, setTab] = useState('drivers');
  const [query, setQuery] = useState('');
  const [params, change] = useSearchParams();
  const workspace = ['championship', 'compare'].includes(params.get('view'))
    ? params.get('view')
    : 'archive';
  const setWorkspace = (view) => change(view === 'archive' ? {} : { view });
  const [comparison, setComparison] = useState([]);
  useEffect(() => {
    const c = new AbortController();
    let active = true;
    setStats(null);
    setFailure('');
    setComparison([]);
    setQuery('');
    (async () => {
      const loaded = [];
      for (const r of events.filter((e) => String(e.season) === season)) {
        if (c.signal.aborted) return;
        loaded.push(await getRaceSummary(r.event_id, c.signal));
      }
      if (active) setStats({ ...archiveTotals(loaded), history: loaded, season });
    })().catch((e) => {
      if (active) setFailure(e.message);
    });
    return () => {
      active = false;
      c.abort();
    };
  }, [events, season]);
  const rows = stats?.[tab] ?? [];
  return (
    <div className="command-season">
      <div className="command-kicker">
        <Link to="/">← OVERVIEW</Link>
        <select
          aria-label="Switch season"
          value={season}
          onChange={(e) => navigate(`/seasons/${e.target.value}?${params}`)}
        >
          {seasonList(events).map((year) => (
            <option key={year} value={year}>
              {year} season
            </option>
          ))}
        </select>
      </div>
      <section className="season-banner">
        <p className="command-label">HISTORICAL ARCHIVE</p>
        <h1>
          {season}
          <span> / SEASON</span>
        </h1>
        <p>
          {races.length} archived races · {races.filter((r) => r.lap_count > 0).length} with lap data
        </p>
      </section>
      <nav className="command-tabs champ-nav" aria-label="Season workspaces">
        {[
          ['archive', 'Race archive'],
          ['championship', 'Championship Lab'],
          ['compare', 'Compare seasons'],
        ].map(([id, label]) => (
          <button
            type="button"
            key={id}
            aria-pressed={workspace === id}
            onClick={() => setWorkspace(id)}
          >
            {label}
          </button>
        ))}
      </nav>
      {workspace !== 'archive' ? (
        failure ? (
          <p role="alert">{failure}</p>
        ) : stats?.season !== season ? (
          <p role="status">Loading season classifications…</p>
        ) : workspace === 'compare' ? (
          <SeasonCompare key={season} events={events} history={stats.history} season={season} />
        ) : (
          <ChampionshipLab key={season} history={stats.history} season={season} />
        )
      ) : (
        <>
          {stats?.season === season && (
            <SeasonForm key={season} history={stats.history} drivers={stats.drivers} />
          )}
          <section className="command-panel">
            <div className="command-panel-heading">
              <h2>Archive points</h2>
              <div className="command-tabs">
                {['drivers', 'teams'].map((t) => (
                  <button key={t} aria-pressed={tab === t} onClick={() => setTab(t)}>
                    {t}
                  </button>
                ))}
              </div>
            </div>
            <p className="command-note">
              Race points in this archive only. Excludes missing sessions, sprint points and other
              adjustments; not official championship standings.
            </p>
            {failure ? (
              <p role="alert">{failure}</p>
            ) : !stats ? (
              <p role="status">Calculating archived race totals…</p>
            ) : (
              <div className="table-wrapper">
                <table className="command-table">
                  <thead>
                    <tr>
                      <th>Rank</th>
                      <th>Name</th>
                      <th>Wins</th>
                      <th>Points</th>
                      {tab === 'drivers' && <th>Compare</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((r, i) => (
                      <tr key={r.code || r.name}>
                        <td>{i + 1}</td>
                        <td>{r.name}</td>
                        <td>{r.wins}</td>
                        <td>
                          <div className="points-cell">
                            <b>{r.points}</b>
                            <span
                              style={{
                                width: `${rows[0]?.points ? Math.max(0, (r.points / rows[0].points) * 100) : 0}%`,
                              }}
                            />
                          </div>
                        </td>
                        {tab === 'drivers' && (
                          <td>
                            <button
                              aria-pressed={comparison.includes(r.code)}
                              disabled={!comparison.includes(r.code) && comparison.length === 2}
                              onClick={() =>
                                setComparison((old) =>
                                  old.includes(r.code)
                                    ? old.filter((c) => c !== r.code)
                                    : [...old, r.code],
                                )
                              }
                            >
                              {comparison.includes(r.code) ? 'Selected' : 'Select'}
                            </button>
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {comparison.length > 0 && tab === 'drivers' && (
              <div className="comparison-grid">
                {stats.drivers
                  .filter((d) => comparison.includes(d.code))
                  .map((d) => (
                    <article key={d.code}>
                      <small>{d.code}</small>
                      <h3>{d.name}</h3>
                      <p>
                        {d.points} points · {d.wins} wins · {d.starts} archived starts
                      </p>
                    </article>
                  ))}
              </div>
            )}
          </section>
          <SeasonDiagram races={races} season={season} />
          <section className="command-panel">
            <div className="command-panel-heading">
              <h2>Race archive</h2>
              <input
                aria-label="Search races"
                placeholder="Search races…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
            <div className="archive-list">
              {races
                .filter((r) => r.event_name.toLowerCase().includes(query.toLowerCase()))
                .map((r) => (
                  <Link key={r.event_id} to={`/seasons/${season}/races/${r.event_id}`}>
                    <span>R{String(r.round_number).padStart(2, '0')}</span>
                    <strong>{r.event_name}</strong>
                    <span>
                      {r.timing_status === 'results-only' ? 'Classification only' : 'Timing records'}
                    </span>
                    <b aria-hidden="true">↗</b>
                  </Link>
                ))}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
