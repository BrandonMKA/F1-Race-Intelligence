import {useState} from 'react';
import FullCircuitReplay from './FullCircuitReplay';
import RaceReplay from './RaceReplay';
import './unified-replay.css';

export default function UnifiedReplay({event,results,laps}){
 const [mode,setMode]=useState('circuit');
 return <><nav className="unified-replay-mode" aria-label="Replay mode"><button type="button" aria-pressed={mode==='circuit'} onClick={()=>setMode('circuit')}>Full race</button><button type="button" aria-pressed={mode==='lap'} onClick={()=>setMode('lap')}>Lap timing only</button></nav>{mode==='circuit'?<FullCircuitReplay key={`${event.event_id}:${event.digest}`} event={event} results={results} laps={laps}/>:<RaceReplay key={event.event_id} event={event} results={results} laps={laps}/>}</>;
}
