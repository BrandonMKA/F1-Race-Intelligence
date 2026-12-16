import FormChart from './FormChart';
import { Link } from 'react-router-dom';
import { fmt, report, group } from '../utils/research.mjs';
import { identity } from '../utils/driverProfiles.mjs';
import { headToHead } from '../utils/constructorProfiles.mjs';
import { Pin } from './Notebook';

export default function ProfileReview({ rows, profile, summaries, team = false }) {
  const stats = report(rows);
  const races = new Map(summaries.map((s) => [s.event.event_id, s]));

  const teammates = [];
  const stints = new Map();
  const pace = [];
  for (const r of rows) {
    const race = races.get(r.event_id);
    if (!race) continue;
    const timed = (race.analytics?.fastest_laps ?? []).filter((l) => l.lap_time_ms > 0);
    const best = timed.find((l) => l.driver_code === r.driver_code);
    if (best) pace.push(100 * (best.lap_time_ms / Math.min(...timed.map((l) => l.lap_time_ms)) - 1));
    for (const d of race.results)
      if (
        d.constructor_name &&
        d.constructor_name === r.constructor_name &&
        d.driver_code !== r.driver_code &&
        identity(d)
      )
        teammates.push({ ...d, event_id: r.event_id });
    for (const s of race.analytics?.stints ?? [])
      if (s.driver_code === r.driver_code && s.compound && s.observed_laps > 0)
        stints.set(s.compound, (stints.get(s.compound) ?? 0) + s.observed_laps);
  }
  const segments = [...group(rows, (r) => r.event_name)]
    .map(([name, list]) => ({ name, races: new Set(list.map((r) => r.event_id)).size, ...report(list) }))
    .filter((r) => r.ranked >= 2 && r.races >= 2)
    .sort((a, b) => a.finish - b.finish);
  const total = rows.reduce((n, r) => n + (r.points ?? 0), 0);
  return (
    <section className="lab-section">
      <div className="lab-line">
        <h2>{team ? 'Constructor' : 'Driver'} form</h2>
        <div className="lab-tools">
          <Pin label={profile.name} />
          <Link
            to={'/research?' + new URLSearchParams({ mode: team ? 'team' : 'driver', a: profile.id })}
          >
            Compare ↗
          </Link>
        </div>
      </div>
      <div className="rc-metrics">
        {[
          ['Mean finish', stats.finish],
          ['Grid gain', stats.gain],
          ['Finish deviation', stats.spread],
          ['Known DNF %', stats.dnf],
        ].map(([name, value]) => (
          <article key={name}>
            <small>{name}</small>
            <strong>{fmt(value)}</strong>
          </article>
        ))}
      </div>
      <p>
        {stats.paired} grid pairs · {stats.known} recognized finish or retirement statuses. DNF share
        excludes unclear classifications. Each car counts separately.
      </p>
      {pace.length > 0 && (
        <p>
          Best lap gap to the fastest observed driver ·{' '}
          {fmt(pace.reduce((a, b) => a + b, 0) / pace.length)}% average across {pace.length} timed
          entries.
        </p>
      )}
      <FormChart rows={rows} team={team}/>
      <div className="lab-columns">
        <div>
          <h3>{team ? 'Recorded points contribution' : 'Teammate results · ahead / behind'}</h3>
          {[...group(team ? rows : teammates, identity)]
            .filter(([id]) => id)
            .map(([id, list]) => {
              const h = headToHead(rows, list);
              const points = list.reduce((sum, r) => sum + (r.points ?? 0), 0);
              return (
                <div className="lab-line" key={id}>
                  <Link to={'/drivers/' + encodeURIComponent(id)}>{list[0].full_name || id}</Link>
                  <strong>
                    {team
                      ? total > 0
                        ? fmt((points / total) * 100) + '%'
                        : '—'
                      : `${h.wins} / ${h.losses}`}
                  </strong>
                </div>
              );
            })}
        </div>
        <div>
          <h3>Best mean finish · repeated Grands Prix</h3>
          {segments.length ? (
            segments.slice(0, 5).map((s) => (
              <div key={s.name} className="lab-line">
                <span>
                  {s.name} · {s.ranked} entries
                </span>
                <strong>{fmt(s.finish)}</strong>
              </div>
            ))
          ) : (
            <p>No repeated results in this selection.</p>
          )}
        </div>
      </div>
      <h3>Recorded laps by compound</h3>
      <div className="lab-bars">
        {[...stints].map(([compound, n]) => (
          <div key={compound}>
            <strong>{compound}</strong>
            <i>
              <b style={{ width: (n / Math.max(...stints.values())) * 100 + '%' }} />
            </i>
            <span>{n}</span>
          </div>
        ))}
      </div>
      <p>
        {stints.size ? 'Counts use known stint summaries.' : 'No recorded stints.'} Grand Prix names may
        cover different layouts.
      </p>
    </section>
  );
}
