import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import './archiveReview.css';

const mb = (bytes) => (bytes == null ? 'Not measured' : (bytes / 1e6).toFixed(2) + ' MB');
const labels = { checked: 'Checked', partial: 'Partial', absent: 'No local files' };
export default function ArchiveReview({ snapshot }) {
  const [report, setReport] = useState(null);
  const [filter, select] = useState('present');
  const [attempt, refresh] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    fetch('/archive-review.json', { cache: 'no-store', signal: controller.signal })
      .then(async (res) => {
        if (!res.ok) throw Error();
        const data = await res.json();
        if (data.snapshot !== snapshot || !Array.isArray(data.events)) throw Error();
        if (!controller.signal.aborted) setReport(data);
      })
      .catch(() => {
        if (!controller.signal.aborted) setReport(false);
      });
    return () => controller.abort();
  }, [snapshot, attempt]);
  const reload = (
    <button
      type="button"
      onClick={() => {
        setReport(null);
        refresh(attempt + 1);
      }}
    >
      Reload report
    </button>
  );
  if (!report)
    return (
      <section className="ops-panel review">
        <h2>Local acquisition audit</h2>
        <p role="status">
          {report === false
            ? 'No matching report. Run python -m pipeline.v2.archive_audit from the project environment.'
            : 'Reading audit…'}
        </p>
        {reload}
      </section>
    );
  const rows = report.events;
  const sum = (k) => rows.reduce((s, r) => s + r[k], 0);
  const visible = rows
    .filter(
      (r) => filter === 'all' || (filter === 'present' ? r.status !== 'absent' : r.status === filter),
    )
    .reverse();
  return (
    <section className="ops-panel review">
      <header>
        <div>
          <small>LOCAL REVIEW / 2023–2026</small>
          <h2>Acquisition audit</h2>
        </div>
        {reload}
      </header>
      <p>
        Checked {new Date(report.checked).toLocaleString()} against the staged archive. Acquisition can
        advance during and after this scan.
      </p>
      <div className="review-status">
        {Object.entries(labels).map(([id, label]) => (
          <button key={id} type="button" aria-pressed={id === filter} onClick={() => select(id)}>
            <b>{rows.filter((r) => r.status === id).length}</b>
            {label}
          </button>
        ))}
      </div>
      <div className="ops-split">
        <div>
          <h3>Storage budgets</h3>
          {Object.entries({
            archive: 'Full telemetry',
            packed: 'Packed browser files',
            build: 'Review build',
          }).map(([key, label]) => (
            <div className="ops-meter" key={key}>
              <div>
                <span>{label}</span>
                <b>
                  {mb(report.sizes[key])} / {mb(report.limits[key])}
                </b>
              </div>
              <div className="ops-track">
                <span
                  style={{ width: Math.min(100, (100 * report.sizes[key]) / report.limits[key]) + '%' }}
                />
              </div>
            </div>
          ))}
          <p>
            {mb(report.sizes.legacy)} of legacy browser files tracked separately.{' '}
            {report.duplicate_groups} matching file groups across retained and staged snapshots account
            for {mb(report.repeated_bytes)} in repeated logical bytes.{' '}
            {Object.values(report.retained).filter(Boolean).length} of{' '}
            {Object.keys(report.retained).length} retained snapshots passed checksum checks.{' '}
            {report.current ? 'Staged and latest match.' : 'Check the latest snapshot pointer.'}
          </p>
        </div>
        <div>
          <h3>Sampling and delivery</h3>
          <p>
            {sum('verified').toLocaleString()} of {sum('eligible').toLocaleString()} listed eligible laps
            matched their expected display samples. {sum('unlisted').toLocaleString()} additional driver
            laps have files without matching eligibility records.
          </p>
          <p>
            {sum('raw_samples').toLocaleString()} original samples →{' '}
            {sum('shown_samples').toLocaleString()} displayed. Largest observed peak speed loss across
            checked laps was{' '}
            {sum('verified') ? Math.max(...rows.map((r) => r.peak_loss)) + ' km/h' : 'unavailable'}.
          </p>
          <p>
            Staged JSON · {mb(report.sizes.snapshot)} uncompressed / {mb(report.gzip_bytes)} estimated
            with gzip.
          </p>
        </div>
      </div>
      <div className="ops-filters">
        <label>
          Show races{' '}
          <select value={filter} onChange={(e) => select(e.target.value)}>
            <option value="present">Packed folders</option>
            <option value="all">All target races</option>
            {Object.entries(labels).map(([id, label]) => (
              <option key={id} value={id}>
                {label}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="table-wrapper">
        <table>
          <thead>
            <tr>
              {[
                'Race',
                'Status',
                'Drivers reported',
                'Verified laps',
                'Coordinate windows',
                'Empty windows',
                'Issues',
              ].map((t) => (
                <th key={t}>{t}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visible.map((r) => (
              <tr key={r.event}>
                <td>
                  <Link to={'/seasons/' + r.event.slice(0, 4) + '/races/' + r.event}>
                    {r.event.slice(0, 4)} R{r.event.slice(5, 7)}
                  </Link>
                </td>
                <td>{labels[r.status]}</td>
                <td>
                  {r.reported}/{r.drivers}
                </td>
                <td>{r.eligible ? r.verified + '/' + r.eligible : '—'}</td>
                <td>{r.expected ? r.windows + '/' + r.expected : '—'}</td>
                <td>{r.expected ? r.empty : '—'}</td>
                <td>
                  {r.issues ? (
                    <details>
                      <summary>{r.issues}</summary>
                      {r.examples.join(', ')}
                    </details>
                  ) : r.status === 'absent' ? (
                    '—'
                  ) : (
                    '0'
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!visible.length && <p>No races match this filter.</p>}
      <p>
        Windows count each driver separately. Explicit empty windows are valid coverage records. Partial
        results can reflect work in progress.
      </p>
    </section>
  );
}
