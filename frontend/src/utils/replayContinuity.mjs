// A missing position is not proof of a retirement. Classification comes from results.
export function outcome(status) {
  const raw=typeof status==='string'?status.trim():'';
  if(!raw||/^(unknown|none|null|n\/a)$/i.test(raw))return {label:'Unknown',kind:'unknown'};
  if(/^(finished|\+\s*\d+\s+laps?)$/i.test(raw))return {label:raw,kind:'finished'};
  if(/^(dns|did not start|withdrawn|did not qualify)$/i.test(raw))return {label:'DNS',kind:'dns'};
  if(/^(dsq|disqualified|excluded)$/i.test(raw))return {label:'DSQ',kind:'dsq'};
  if(/^(dnf|retired|not finished|did not finish|accident|collision|collision damage|engine|gearbox|transmission|hydraulics|electrical|suspension|brakes|puncture|overheating|power unit|mechanical|damage|wheel|fuel pressure)$/i.test(raw))return {label:'DNF',kind:'dnf'};
  return {label:raw,kind:'other'};
}
export function joinPoints(windows,code){
  const byTime=new Map();
  for(const w of windows){
    const trace=w.traces.find(t=>t.code===code);
    for(const p of trace?.points??[]){const t=p.t+w.offset;byTime.set(t,{t,x:p.x,y:p.y});}
  }
  return [...byTime.values()].sort((a,b)=>a.t-b.t);
}
export function advanceClock(time,delta,end,window,ready){
  const target=Math.min(end,time+Math.max(0,delta));
  const index=Math.min(Math.max(0,Math.ceil(end/window)-1),Math.floor(time/window));
  const next=(index+1)*window;
  if(next<end&&target>=next&&!ready.has(index+1))return Math.max(time,next-.001);
  return target;
}
export function driverState({status,observed,hasPast,hasFuture,complete,atEnd,loading=false}){
  const final=outcome(status);
  if(loading)return 'Buffering';
  if(atEnd&&final.kind!=='unknown')return `Final: ${final.label}`;
  if(observed)return 'On trace';
  if(final.kind==='dns'&&!hasPast&&!hasFuture&&complete)return 'DNS';
  if(final.kind==='dnf'&&complete&&hasPast&&!hasFuture)return 'DNF · last trace ended';
  return hasPast?'Location unavailable':'No recorded location';
}
export function lapState(row,lap,lastLap,status){
  const final=outcome(status);
  if(row.recorded)return row.position===null?'Lap recorded · rank unavailable':'Recorded';
  if(final.kind==='dns'&&!lastLap)return 'DNS';
  if(final.kind==='dnf'&&lastLap>0&&lap>lastLap)return 'DNF · past last recorded lap';
  return 'Not observed';
}
