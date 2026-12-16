export function venues(events){
 const groups=new Map();
 for(const e of events){if(!e.event_name||!e.event_id)continue;const id=e.event_name.trim().normalize('NFC').toLowerCase();const g=groups.get(id)||{id,name:e.event_name,events:[]};if(!g.events.some(x=>x.event_id===e.event_id))g.events.push(e);groups.set(id,g);}
 return [...groups.values()].map(g=>({...g,events:g.events.sort((a,b)=>b.season-a.season||b.round_number-a.round_number)})).sort((a,b)=>a.name.localeCompare(b.name));
}
export function fastest(summary){return (summary?.analytics?.fastest_laps||[]).filter(r=>Number.isFinite(r.lap_time_ms)&&r.lap_time_ms>0).sort((a,b)=>a.lap_time_ms-b.lap_time_ms)[0]||null;}
export function coordinates(v,m,w,code){
 if(v.event_id!==m.event_id||v.race_digest!==m.race_digest||v.session_key!==m.session_key||v.start!==m.start||v.index!==w.index||v.offset!==w.offset||v.duration!==w.duration||v.code!==code)throw Error('Coordinate identity mismatch');
 const c=v.columns;if(!c||!Array.isArray(c.t)||c.t.length>20000||!['x','y'].every(k=>Array.isArray(c[k])&&c[k].length===c.t.length))throw Error('Invalid columns');
 const points=c.t.map((t,i)=>({t,x:c.x[i],y:c.y[i]}));if(points.some((p,i)=>![p.t,p.x,p.y].every(Number.isFinite)||Math.abs(p.x)>1e7||Math.abs(p.y)>1e7||(p.x===0&&p.y===0)||p.t<0||p.t>w.duration||(i>0&&p.t<=points[i-1].t)))throw Error('Invalid observations');return points;
}
export function segments(points,maxGap=1){const out=[];for(let i=1;i<points.length;i++){const a=points[i-1],b=points[i];if(b.t-a.t<=maxGap)out.push({a,b});}return out;}

export function recordedWindows(manifest) {
  const {bounds, windows, session_key, start, duration, window} = manifest;
  if (!Number.isInteger(session_key) || !Number.isFinite(Date.parse(start)) ||
      !Number.isFinite(duration) || duration <= 0 || duration > 21600 || window !== 300 ||
      !Array.isArray(bounds) || bounds.length !== 4 ||
      !bounds.every(n => Number.isFinite(n) && Math.abs(n) <= 1e7) ||
      bounds[2] <= bounds[0] || bounds[3] <= bounds[1] ||
      !Array.isArray(windows) || windows.length > 72) throw Error('Invalid coordinate index');
  return windows.filter((w,i) => w.index === i && w.offset === i * window &&
    w.duration > 0 && w.duration === Math.min(window, duration - w.offset) &&
    Array.isArray(w.ready) && w.ready.length && w.ready.length <= 32 && new Set(w.ready).size === w.ready.length && w.ready.every(c => /^[A-Z0-9]{3}$/.test(c)));
}

const distance = (a,b) => Math.hypot(a.x-b.x, a.y-b.y);

// A pass must return near an observed point in the same direction, spanning
// both axes of the session. Never add a closing edge or bridge a dropout.
export function findPass(points, [left,bottom,right,top]) {
  const width = right-left, height = top-bottom;
  const span = Math.hypot(width,height);
  let begin = 0, best = null, bestGap = span * .009;
  const lengths = [0];
  for (let i=1; i<points.length; i++) {
    const a = points[i-1], b = points[i], step = distance(a,b);
    lengths.push(lengths[i-1]+step);
    if (b.t-a.t > 1 || step > span*.065) begin = i;
    if (i-begin < 60 || !step) continue;
    // Bound work for malformed high-frequency records.
    if (i-begin > 2000) begin=i-2000;
    // Search backwards so the first qualifying return represents one traversal.
    for (let j=i-60; j>=begin && lengths[i]-lengths[j] <= 4.5*span; j--) {
      const p = points[j], q = points[j+1];
      if (b.t-p.t < 40 || lengths[i]-lengths[j] < 1.9*span ||
          Math.abs(p.x-b.x) > span*.009 || Math.abs(p.y-b.y) > span*.009) continue;
      const gap = distance(p,b);
      if (gap > span*.009 || (q.x-p.x)*(b.x-a.x)+(q.y-p.y)*(b.y-a.y) <= .6*distance(p,q)*step) continue;
      const pass = points.slice(j,i+1);
      const xs = pass.map(r=>r.x), ys = pass.map(r=>r.y);
      if (Math.max(...xs)-Math.min(...xs) < .85*width ||
          Math.max(...ys)-Math.min(...ys) < .85*height) continue;
      if (gap >= bestGap) break;
      best = pass;
      bestGap = gap;
      break;
    }
  }
  return best;
}

// Try rigid rotations only. The same projection applies to both traces.
export function fitTrack(points, width, height, rotate=true) {
  let best;
  for (let degrees=0; degrees<(rotate?180:1); degrees+=3) {
    const angle = degrees*Math.PI/180, c = Math.cos(angle), s = Math.sin(angle);
    const turn = p => [p.x*c+p.y*s, p.x*s-p.y*c];
    let l=Infinity, r=-Infinity, t=Infinity, b=-Infinity;
    for (const p of points) {
      const [x,y]=turn(p);
      l=Math.min(l,x); r=Math.max(r,x); t=Math.min(t,y); b=Math.max(b,y);
    }
    const scale=.89*Math.min(width/Math.max(1,r-l),height/Math.max(1,b-t));
    if (!best || scale>best.scale) best={scale,degrees, project(p) {
      const [x,y]=turn(p);
      return [width/2+(x-(l+r)/2)*scale,height/2+(y-(t+b)/2)*scale];
    }};
  }
  return best;
}

// Compare incoming/outgoing chords over a fixed number of samples.
// This is a heading change in the provider plane, not an official corner.
export function pathInsights(points,reach=4){
  let distance=0;
  return points.map((p,i)=>{
    if(i)distance+=Math.hypot(p.x-points[i-1].x,p.y-points[i-1].y);
    const a=points[i-reach],b=points[i+reach];
    let turn=null;
    if(a&&b){
      const x=p.x-a.x,y=p.y-a.y,u=b.x-p.x,v=b.y-p.y;
      if((x||y)&&(u||v))turn=Math.atan2(x*v-y*u,x*u+y*v)*180/Math.PI;
    }
    return {distance,turn};
  });
}
