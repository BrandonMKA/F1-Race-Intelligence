import Backtest from './Backtest';
import { useEffect, useState } from 'react';
import { getEvents, getRaceSummary } from '../api/f1Api.js';
import { priorEvents, train } from '../utils/predictions.mjs';
import './race-workspaces.css';
export default function PredictionLab({event,results}) {
  const [state,setState]=useState({loading:true});
  useEffect(()=>{
    const controller=new AbortController();
    (async()=>{
      const events=priorEvents(await getEvents(),event), history=[];
      for(const e of events){
        history.push(await getRaceSummary(e.event_id,controller.signal));
      }
      if(!controller.signal.aborted)setState({history});
    })().catch(error=>{if(!controller.signal.aborted)setState({error:error.message})});
    return ()=>controller.abort();
  },[event]);
  if(state.loading)return <p role="status">Loading prior race classifications…</p>;
  if(state.error)return <p role="alert">Prediction unavailable: {state.error}</p>;
  const history=state.history;
  const model=train(history,results.map(r=>r.driver_code));
  const fmt=v=>v===null?'Unavailable':`${(v*100).toFixed(1)} pp`;
  return <section className="rc-panel prediction-workspace"><Backtest event={event}/><p className="command-label">PREDICTIONS / HISTORICAL FORM</p><h2>Historical form benchmark</h2><p>Retrospective estimate using only up to 12 earlier archived races in this season and the target race participant list. Lower expected finish percentile is better. Not a win probability or official prediction.</p>
    {history.length<6&&<p role="status">Limited history: model selection and evaluation may be unavailable or unreliable.</p>}
    <div className="rc-metrics">{[['Prior races',history.length],['Recency weight',model.decay],['Holdout MAE',fmt(model.test.mae)],['Unweighted baseline',fmt(model.baseline.mae)]].map(([k,v])=><article key={k}><small>{k}</small><strong>{v}</strong></article>)}</div>
    <p>Chronological tuning, then evaluation on up to three most recent prior races ({model.test.count} driver predictions). Each evaluation uses only earlier rounds. Missing rounds are not imputed.</p>
    <div className="table-wrapper" tabIndex={0}><table><thead><tr><th>Driver</th><th>Prior results</th><th>Estimated finish percentile</th></tr></thead><tbody>{model.predictions.map(p=><tr key={p.code}><td>{p.code}</td><td>{p.count}</td><td>{p.score===null?'Insufficient history':<div className="prediction-meter"><span>{(p.score*100).toFixed(1)}%</span><div aria-hidden="true"><i style={{width:`${p.score*100}%`}}/></div></div>}</td></tr>)}</tbody></table></div>
    <p className="rc-muted">No qualifying, weather, grid, target finish, points or lap data used as features. No uncertainty calibration. Historical driver codes are assumed consistent within the season.</p></section>;
}
