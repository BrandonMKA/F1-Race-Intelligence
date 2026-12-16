import { Link } from 'react-router-dom';
import { identity } from '../utils/driverProfiles.mjs';
import { teamColor } from '../utils/replayCamera.mjs';

export default function ResultsTable({ results }) {
  return (
    <section className="data-panel">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">Classification</p>
          <h3>Race results</h3>
        </div>

        <span className="record-count">
          {results.length} drivers
        </span>
      </div>

      <div className="table-wrapper" tabIndex={0}>
        <table>
          <thead>
            <tr>
              <th>Finish</th>
              <th>Driver</th>
              <th>Constructor</th>
              <th>Grid</th>
              <th>Points</th>
              <th>Status</th>
            </tr>
          </thead>

          <tbody>
            {results.map((result) => (
              <tr key={result.driver_id}>
                <td className="position-cell">
                  {result.finish_position ?? "—"}
                </td>

                <td>
                  <div className="driver-cell" style={{borderColor:teamColor(result.constructor_name)}}>
                    <strong>{identity(result)?<Link to={`/drivers/${encodeURIComponent(identity(result))}`}>{result.driver_code}</Link>:result.driver_code}</strong>
                    <span>{result.full_name}</span>
                  </div>
                </td>

                <td>{result.constructor_name?.trim()?<Link to={`/constructors/${encodeURIComponent(result.constructor_name.trim().normalize('NFC').toLowerCase())}`}>{result.constructor_name}</Link>:'—'}</td>
                <td>{result.grid_position === 0 ? "Pit lane" : result.grid_position ?? "—"}</td>
                <td>{result.points ?? "—"}</td>
                <td>{result.status ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}