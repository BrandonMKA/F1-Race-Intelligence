import { useEffect, useState } from 'react';
import { getManifest } from '../api/f1Api';

const pct = (n) => (100 * n).toFixed(1) + '%';
export default function Backtest({ event }) {
  const [data, setData] = useState(null),
    [target, setTarget] = useState(2);
  useEffect(() => {
    const ctrl = new AbortController();
    Promise.all([
      getManifest(),
      fetch(import.meta.env.BASE_URL + 'research-model.json', { signal: ctrl.signal }).then((r) =>
        r.json(),
      ),
    ])
      .then(([m, file]) => {
        if (file.version !== 1 || file.snapshot !== m.snapshot_id) throw Error();
        const report = file.reports[event.event_id];
        if (!report)
          return setData({
            message:
              'No trained model for this round. The first 20 archived races form the initial training set.',
          });
        if (report.digest !== event.digest) throw Error();
        setData({ report, features: file.features, targets: file.targets });
      })
      .catch(() => {
        if (!ctrl.signal.aborted)
          setData({
            message:
              'Offline model unavailable for this snapshot. Historical form remains available below.',
          });
      });
    return () => ctrl.abort();
  }, [event]);
  if (!data || data.message)
    return <p role="status">{data?.message ?? 'Opening walk-forward results…'}</p>;
  const { report, features, targets } = data;
  const { test, weights, scores } = report;
  const rows = Object.entries(scores).sort(([, a], [, b]) =>
    target ? b[target] - a[target] : a[0] - b[0],
  );
  const count = !test ? 0 : target ? test.bins[target - 1].reduce((n, b) => n + b[0], 0) : test.count;
  const score = (i) =>
    !count
      ? '—'
      : target
        ? (test.errors[i][target] / count).toFixed(4)
        : ((100 * test.errors[i][0]) / count).toFixed(2) + ' pp';
  return (
    <section className="lab-section">
      <small>Walk-forward validation / Race start</small>
      <h2>Retrospective forecast</h2>
      <p>
        Trained on {(target === 4 ? report.dnf_training : report.training).toLocaleString()} entries from{' '}
        {report.history} earlier races. Assumes the archived grid and roster were known. Outcomes from
        this round are withheld.
      </p>
      <nav className="review-tabs" aria-label="Forecast target">
        {targets.map((name, i) => (
          <button key={name} aria-pressed={target === i} onClick={() => setTarget(i)}>
            {name}
          </button>
        ))}
      </nav>
      <div className="rc-metrics">
        {[
          ['Prior test entries', count],
          [target ? 'Brier score' : 'Finish MAE', score(0)],
          [target ? 'Prior rate baseline' : 'Grid baseline', score(1)],
          ['Training races', report.history],
        ].map(([k, v]) => (
          <article key={k}>
            <small>{k}</small>
            <strong>{v}</strong>
          </article>
        ))}
      </div>
      <p>
        {target
          ? 'Independent probability estimates per entry. They need not sum to a field total. Points means any positive race points.'
          : 'Expected finish percentile runs from first (0%) to last (100%).'}{' '}
        Lower validation error is better. Evaluation expands one archived race at a time.
      </p>
      {target === 4 && (
        <p>
          Conditional on a recognized finish or retirement label. Unclear statuses, DNS and
          disqualifications are excluded. This estimates a broad outcome including collisions, not
          mechanical failure alone.
        </p>
      )}
      <div className="lab-columns">
        <div className="lab-bars">
          {rows.map(([code, values]) => (
            <div key={code}>
              <strong>{code}</strong>
              <i>
                <b style={{ width: pct(values[target]) }} />
              </i>
              <span>{pct(values[target])}</span>
            </div>
          ))}
        </div>
        <div>
          <h3>Feature effects · {targets[target]}</h3>
          {features.map((name, i) => (
            <div className="lab-line" key={name}>
              <span>{name}</span>
              <b>{weights[target][i].toFixed(3)}</b>
            </div>
          ))}
          <p>
            Change per training standard deviation in{' '}
            {target ? 'log odds' : 'finish fraction before clipping'}. Coefficients describe model
            associations. Driver and team history resets each season.
          </p>
          {test && target > 0 && (
            <>
              <h3>Calibration · earlier tests</h3>
              <div className="table-wrapper" tabIndex={0}>
                <table>
                  <thead>
                    <tr>
                      <th>Mean estimate</th>
                      <th>Observed</th>
                      <th>N</th>
                    </tr>
                  </thead>
                  <tbody>
                    {test.bins[target - 1].map(
                      ([n, total, hits], i) =>
                        n > 0 && (
                          <tr key={i}>
                            <td>{pct(total / n)}</td>
                            <td>{pct(hits / n)}</td>
                            <td>{n}</td>
                          </tr>
                        ),
                    )}
                  </tbody>
                </table>
              </div>
              <p>
                Ten percentage point bins. Sparse bins have high uncertainty. Estimates are uncalibrated.
              </p>
            </>
          )}
          {test && target === 0 && (
            <>
              <h3>Recent finish error</h3>
              <div className="table-wrapper" tabIndex={0}>
                <table>
                  <thead>
                    <tr>
                      <th>Race</th>
                      <th>Model</th>
                      <th>Grid</th>
                    </tr>
                  </thead>
                  <tbody>
                    {test.recent.map(([id, m, b]) => (
                      <tr key={id}>
                        <td>{id.slice(0, -5)}</td>
                        <td>{pct(m)}</td>
                        <td>{pct(b)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
