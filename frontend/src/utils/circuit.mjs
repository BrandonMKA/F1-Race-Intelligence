export const MAX_GAP = 1;
export function validateWindow(r,event,reference,lap) {
  if(r?.schema_version!==1||r.event_id!==event.event_id||r.race_digest!==event.digest||r.driver_code!==reference||r.reference_lap!==lap||!Number.isFinite(r.duration)||r.duration<=0||r.duration>300||!Array.isArray(r.traces)||r.traces.length<1||r.traces.length>4||r.traces[0].code!==reference) throw Error('Missing or stale circuit window. Acquire it locally.');
  const seen=new Set();
  for(const trace of r.traces){
    if(!/^[A-Z0-9]{3}$/.test(trace.code)||seen.has(trace.code)||!Array.isArray(trace.points)||trace.points.length>20000)throw Error('Invalid circuit trace');
    seen.add(trace.code);let prev=-1;
    for(const p of trace.points){if(![p.t,p.x,p.y].every(Number.isFinite)||p.t<=prev||p.t<0||p.t>r.duration||Math.abs(p.x)>1e7||Math.abs(p.y)>1e7)throw Error('Invalid circuit point');prev=p.t;}
  }
  if(r.traces[0].points.length<2)throw Error('Insufficient reference coverage');
  return r;
}
export function atTime(points,t){
  let lo=0,hi=points.length;
  while(lo<hi){const mid=(lo+hi)>>1;if(points[mid].t<t)lo=mid+1;else hi=mid;}
  const b=points[lo],a=points[lo-1];
  if(b?.t===t)return b;
  if(!a||!b||b.t-a.t>MAX_GAP)return null;
  const f=(t-a.t)/(b.t-a.t);
  return {t,x:a.x+(b.x-a.x)*f,y:a.y+(b.y-a.y)*f};
}
export function projection(traces){
  let minX=Infinity,maxX=-Infinity,minY=Infinity,maxY=-Infinity;
  for(const tr of traces)for(const p of tr.points){minX=Math.min(minX,p.x);maxX=Math.max(maxX,p.x);minY=Math.min(minY,p.y);maxY=Math.max(maxY,p.y);}
  const scale=Math.min(680/Math.max(1,maxX-minX),360/Math.max(1,maxY-minY));
  return p=>[380+(p.x-(minX+maxX)/2)*scale,220-(p.y-(minY+maxY)/2)*scale];
}
export function tracePath(points,project){return points.map((p,i)=>`${!i||p.t-points[i-1].t>MAX_GAP?'M':'L'}${project(p).join(' ')}`).join(' ');}
