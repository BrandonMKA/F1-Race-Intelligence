import { simulate, pitWindow } from './strategy.mjs';
const byId = id => document.getElementById(id);
function chart(canvas, values, selected) {
  const ctx = canvas.getContext('2d'), w = canvas.width, h = canvas.height;
  ctx.clearRect(0, 0, w, h);
  const good = values.filter(v => v !== null && Number.isFinite(v));
  if (!good.length) return;
  const lo = Math.min(...good), hi = Math.max(...good);
  const x = i => 55 + i * (w - 80) / Math.max(1, values.length - 1);
  const y = v => h - 35 - (v - lo) * (h - 65) / Math.max(0.01, hi - lo);
  ctx.fillStyle = '#b4c3c2'; ctx.font = '13px system-ui';
  ctx.fillText(lo.toFixed(1), 5, h - 35); ctx.fillText(hi.toFixed(1), 5, 30);
  ctx.strokeStyle = '#a6ebd2'; ctx.lineWidth = 2.5; ctx.beginPath();
  let active = false;
  values.forEach((v, i) => {
    if (v === null || !Number.isFinite(v)) { active = false; return; }
    if (active) ctx.lineTo(x(i), y(v)); else ctx.moveTo(x(i), y(v));
    active = true;
  });
  ctx.stroke();
  if (selected >= 0 && Number.isFinite(values[selected])) {
    ctx.fillStyle = '#ffca75'; ctx.beginPath(); ctx.arc(x(selected), y(values[selected]), 5, 0, Math.PI * 2); ctx.fill();
  }
}
function scenario() {
  const pit = Number(byId('pit').value), loss = Number(byId('loss').value);
  const plan = {distance:50,base:89,loss,stints:[{start:1,compound:'A'},{start:pit,compound:'B'}],compounds:{A:{offset:0,degradation:.12},B:{offset:.65,degradation:.045}}};
  const selected = simulate(plan), window = pitWindow(plan);
  byId('pit-value').textContent = pit; byId('loss-value').textContent = loss;
  byId('total').textContent = selected.total.toFixed(1) + ' s';
  byId('best').textContent = 'Lap ' + window.best.first;
  byId('delta').textContent = Math.max(0, selected.total-window.best.total).toFixed(1) + ' s';
  chart(byId('window'), window.choices.map(v=>v.total), pit-2);
  byId('chart-description').textContent = 'Possible first stops: laps 2–50. The highlighted point is your selected stop. Lower time is better under these fictional assumptions.';
}
for (const name of ['pit','loss']) byId(name).addEventListener('input',scenario);
scenario();
const option = (value,label) => {const el=document.createElement('option');el.value=value;el.textContent=label;return el;};
function row(parent, values) {
  const tr=document.createElement('tr');
  for (const value of values) {const td=document.createElement('td');td.textContent=value??'—';tr.append(td);}
  parent.append(tr);
}
async function archive() {
  const response = await fetch('./research.json', {credentials:'omit'});
  if (!response.ok) throw Error('Archive unavailable');
  const {events} = await response.json();
  if (!events.length) {
    byId('archive-status').textContent='Real race data is withheld while distribution permissions are reviewed. The strategy demonstration above uses fictional values.';
    return;
  }
  byId('archive-status').textContent='Only explicitly reviewed result and lap-time subsets are included. Coverage is intentionally limited.';
  byId('research').hidden=false;
  const race=byId('race'),driver=byId('driver');
  events.forEach(e=>race.append(option(e.event_id,e.label)));
  function laps() {
    const event=events.find(e=>e.event_id===race.value);
    const records=event.pace.filter(l=>l.driver_code===driver.value);
    const map=new Map(records.map(l=>[l.lap_number,l.lap_time_ms===null?null:l.lap_time_ms/1000]));
    const values=Array.from({length:Math.max(0,...map.keys())},(_,i)=>map.get(i+1)??null);
    chart(byId('lap-chart'),values,-1);
    byId('lap-description').textContent=values.filter(v=>v!==null).length+' available laps; gaps are not interpolated.';
    byId('lap-table').replaceChildren();
    values.forEach((v,i)=>row(byId('lap-table'),[i+1,v===null?'Unavailable':v.toFixed(3)]));
  }
  function show() {
    const event=events.find(e=>e.event_id===race.value);
    byId('credit').textContent=event.credits.join(' | ');
    byId('results').replaceChildren();
    event.results.forEach(r=>row(byId('results'),[r.finish_position,r.driver_code,r.points]));
    byId('pace').hidden=!event.pace.length;
    driver.replaceChildren();
    [...new Set(event.pace.map(l=>l.driver_code))].sort().forEach(code=>driver.append(option(code,code)));
    if(event.pace.length) laps();
  }
  race.addEventListener('change',show);driver.addEventListener('change',laps);show();
}
archive().catch(()=>{byId('archive-status').textContent='The isolated research package could not be loaded.';});
