import { permits } from '../api/capabilities.mjs';
import { Shortcuts } from '../components/Notebook';
import { Link } from 'react-router-dom';
import { useEffect, useState } from 'react';
import { getRaceSummary } from '../api/f1Api';
import { seasonList, raceOrder } from '../utils/seasonStats.mjs';
import { teamColor } from '../utils/replayCamera.mjs';
import { fastest } from '../utils/circuitProfiles.mjs';
import { clock } from '../utils/raceMetrics.mjs';
import RaceDiscovery from '../components/RaceDiscovery';

function RaceBrief({ events }) {
  const [index, select] = useState(0);
  const event = events[index];
  const link = `/seasons/${event.season}/races/${event.event_id}`;
  return (
    <section className="home-feature brief">
      <div className="home-line">
        <small>{index ? 'Race review' : 'Latest race'}</small>
        <div>
          <button
            type="button"
            aria-label="Earlier race"
            disabled={index === events.length - 1}
            onClick={() => select(index + 1)}
          >
            ←
          </button>
          <span>
            {event.season} / R{event.round_number}
          </span>
          <button
            type="button"
            aria-label="Later race"
            disabled={!index}
            onClick={() => select(index - 1)}
          >
            →
          </button>
        </div>
      </div>
      <LatestRace key={event.event_id} event={event} link={link} />
      <nav aria-label="Featured race analysis">
        {[
          ['replay', 'Replay'],
          ['telemetry', 'Telemetry'],
          ['strategy', 'Strategy'],
        ].filter(([view]) => permits(event, view)).map(([view, label]) => (
          <Link key={view} to={link + '?view=' + view}>
            {label} ↗
          </Link>
        ))}
      </nav>
    </section>
  );
}
function LatestRace({ event, link }) {
  const [race, setRace] = useState(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const ctrl = new AbortController();
    getRaceSummary(event.event_id, ctrl.signal)
      .then(setRace)
      .catch(() => {
        if (!ctrl.signal.aborted) setFailed(true);
      });
    return () => ctrl.abort();
  }, [event]);
  const best = fastest(race);
  return (
    <div className="brief-body" aria-live="polite">
      <h2>
        <Link to={link}>{event.event_name} ↗</Link>
      </h2>
      {race ? (
        <>
          {[1, 2, 3].map((place) => {
            const r = race.results.find((row) => row.finish_position === place);
            return (
              <div
                key={place}
                className="home-finisher"
                style={{ '--team': teamColor(r?.constructor_name) }}
              >
                <b>0{place}</b>
                <strong>{r?.full_name || r?.driver_code || 'Unavailable'}</strong>
                <span>{r?.constructor_name}</span>
              </div>
            );
          })}
          <div className="home-best">
            {best ? (
              <>
                <span>Fastest observed lap</span>
                <strong>
                  {best.driver_code} · {clock(best.lap_time_ms)}
                </strong>
              </>
            ) : (
              'No timed laps available'
            )}
          </div>
        </>
      ) : (
        <p role="status">{failed ? 'Race summary unavailable' : 'Reading classification…'}</p>
      )}
    </div>
  );
}

function ArchiveBars({ events, seasons }) {
  const groups = seasons.map((year) => {
    const races = events.filter((e) => Number(e.season) === year);
    return { year, count: races.length, timed: races.filter((e) => e.lap_count > 0).length };
  });
  const max = Math.max(...groups.map((g) => g.count));
  return (
    <section className="home-feature">
      <div className="home-line">
        <small>Season archive</small>
        <span>{seasons.length} seasons</span>
      </div>
      <h2>Race coverage</h2>
      <div className="year-chart">
        {groups.reverse().map(({ year, count, timed }) => (
          <Link
            key={year}
            to={`/seasons/${year}`}
            title={`${year}, ${count} races, ${timed} with lap rows`}
          >
            <strong>{count}</strong>
            <i style={{ height: `${(count / max) * 72}%` }}>
              <i style={{ height: `${(timed / count) * 100}%` }} />
            </i>
            <span>{year}</span>
            <b>
              {timed} of {count} with lap rows
            </b>
          </Link>
        ))}
      </div>
      <div className="year-key">
        <span>With lap rows</span>
        <span>Without lap rows</span>
      </div>
      <nav className="year-links">
        <Link to={'/seasons/' + seasons[0] + '?view=championship'}>Play season ↗</Link>
        <Link to={'/seasons/' + seasons[0] + '?view=compare'}>Compare seasons ↗</Link>
      </nav>
    </section>
  );
}

export default function HomePage({ events }) {
  const seasons = seasonList(events);
  const latest = [...events].sort(raceOrder).at(-1);
  const link = `/seasons/${latest.season}/races/${latest.event_id}`;
  return (
    <div className="command-home">
      <section className="garage">
        <picture>
          <source media="(max-width: 700px)" srcSet={import.meta.env.BASE_URL + 'art/hero-car.svg'} />
          <img src={import.meta.env.BASE_URL + 'art/garage.jpg'} alt="" fetchPriority="high" />
        </picture>
        <div>
          <small>
            Formula 1 &nbsp; / &nbsp; {seasons.at(-1)} — {seasons[0]}
          </small>
          <h1>
            Race
            <br />
            Intelligence
          </h1>
          <p>
            Trace a driver’s race from the grid to the flag. Explore{' '}
            {events.reduce((a, e) => a + (e.lap_count || 0), 0).toLocaleString()} archived lap records.
          </p>
          <div className="garage-links">
            <Link to={link}>Latest race ↗</Link>
            <Link to="/circuits">Explore circuits</Link>
          </div>
        </div>
      </section>
      <Shortcuts home />
      <div className="home-pair">
        <RaceBrief events={[...events].sort(raceOrder).reverse()} />
        <ArchiveBars events={events} seasons={seasons} />
      </div>
      <RaceDiscovery events={events} />
    </div>
  );
}
