import {useMemo} from 'react';
import {buildEvents,eventsAt} from '../utils/replayEvents.mjs';
import './replay-events.css';
export default function ReplayEvents({timing,laps,time,focus}){
  const all=useMemo(()=>buildEvents(timing,laps),[timing,laps]);
  const selected=useMemo(()=>focus?all.filter(e=>e.code===focus):all,[all,focus]);
  const visible=eventsAt(selected,time);
  return <section className="race-event-panel" aria-label="Recorded lap events"><header><div><p className="command-label">PIT WALL / LAP OBSERVATIONS</p><h3>{focus?`${focus} activity`:'Race activity'}</h3></div><span>EST. CLOCK</span></header><div className="race-event-list">{visible.length?visible.map(e=><article key={e.id} className={`race-event race-event-${e.kind}`}><span className="race-event-icon" aria-hidden="true">{e.kind==='tire'?'◉':e.kind==='position'?'↕':'↳'}</span><div><strong>{e.code} <small> LAP {e.lap}</small></strong><p>{e.label}</p></div><time>{Math.floor(e.time/60)}:{String(Math.floor(e.time%60)).padStart(2,'0')}</time></article>):<p className="rp-note">No recorded events at this point in playback.</p>}</div><p className="rp-note">Pit flags and rank changes are shown at estimated lap completion. A rank gain is not necessarily an on-track overtake.</p></section>;
}
