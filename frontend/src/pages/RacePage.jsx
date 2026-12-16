import {Pin} from '../components/Notebook';
import { Link, useNavigate, useParams } from "react-router-dom";

import RaceDashboard from "../components/RaceDashboard";

function RacePage({ events }) {
  const { season, eventId } = useParams();
  const navigate = useNavigate();
  const selectedEvent = events.find(
    (event) => String(event.event_id) === String(eventId)
  );

  if (!selectedEvent) {
    return (
      <div>
        <div className="empty-panel">
          <h2>Race not found</h2>
          <p>The requested race is not available in the loaded dataset.</p>
          <Link className="text-link" to={`/seasons/${season}`}>
            Return to the season
          </Link>
        </div>
      </div>
    );
  }

  const year=selectedEvent.season;
  const rounds=events.filter(e=>e.season===year).sort((a,b)=>a.round_number-b.round_number);
  return (
    <div>
      <div className="breadcrumb-row">
        <Link to="/">Overview</Link>
        <span aria-hidden="true">/</span>
        <Link to={`/seasons/${year}`}>{year}</Link>
        <span aria-hidden="true">/</span>
        <select aria-label="Switch archived race" value={eventId} onChange={e=>navigate(`/seasons/${year}/races/${e.target.value}`)}>
          {rounds.map(r=><option key={r.event_id} value={r.event_id}>R{r.round_number} · {r.event_name}</option>)}
        </select>
        <Pin label={year+' · '+selectedEvent.event_name}/>
      </div>

      <RaceDashboard eventId={eventId} />
    </div>
  );
}

export default RacePage;
