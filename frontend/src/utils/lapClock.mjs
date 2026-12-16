// Keep the source units and bounds used by pipeline/v2/telemetry.py.
const limits = {speed:500, throttle:100, brake:100, n_gear:8, rpm:25000};
const positiveInt = n => Number.isInteger(n) && n > 0;

export function matchesEntry(record, event, driver) {
  return positiveInt(record?.session_key) && positiveInt(record.driver_number) &&
    (event.entry_session_key === undefined || event.entry_session_key === record.session_key) &&
    driver?.driver_number === record.driver_number;
}

export function validateIdentity(record, event, driver, lap) {
  if (!driver || !event.digest || record?.schema_version !== 1 ||
      record.event_id !== event.event_id || record.race_digest !== event.digest ||
      record.driver_code !== driver.driver_code || record.lap !== lap ||
      !matchesEntry(record, event, driver)) {
    throw Error('Race, driver or lap identity mismatch');
  }
}

export function validateTrace(record,event,driver,lap) {
  validateIdentity(record,event,driver,lap);
  const {duration,samples}=record;
  if (!positiveInt(lap) || lap>300 || record.source!=='OpenF1 car_data' ||
      !Number.isFinite(duration) || duration<1 || duration>300 ||
      !Array.isArray(samples) || !samples.length || samples.length>20000)
    throw Error('Invalid trace metadata');
  let prev=-1;
  for (const row of samples) {
    if (!Number.isFinite(row?.t) || row.t<=prev || row.t<0 || row.t>duration)
      throw Error('Invalid sample clock');
    prev=row.t;
    for (const [key,max] of Object.entries(limits)) {
      const value=row[key];
      if (value!==null && (!Number.isFinite(value) || value<0 || value>max ||
          (key==='n_gear' && !Number.isInteger(value)))) throw Error('Invalid '+key+' sample');
    }
  }
  if (!samples.some(row=>row.speed!==null)) throw Error('No recorded speed');
  return record;
}

export function sameSession(records) {
  return new Set(records.map(r=>r.session_key)).size<=1 &&
    new Set(records.map(r=>r.driver_number)).size===records.length;
}

export function lapTiming(laps,code,lap,record) {
  const rows=laps.filter(r=>r.driver_code===code && r.lap_number===lap);
  if (rows.length!==1 || !positiveInt(rows[0].lap_time_ms))
    return {issue:'No unique timed lap'};
  const row=rows[0];
  const total=row.lap_time_ms;
  const sectors=[row.sector_1_ms,row.sector_2_ms,row.sector_3_ms];
  const issue=record && (record.driver_code!==code || record.lap!==lap || Math.round(record.duration*1000)!==total)
    ? 'Trace duration or identity differs'
    : !sectors.every(positiveInt) ? 'Incomplete sector times'
    : sectors.reduce((a,b)=>a+b,0)!==total ? 'Sector sum differs' : '';
  return {total,sectors:issue?null:sectors,compound:row.compound,issue};
}

// Use each driver's own cumulative sector clock. Never scale either trace to fit.
export function sectorTrace(record,timing,sector) {
  if (sector===0) return {...record,offset:0};
  if (!timing.sectors || ![1,2,3].includes(sector)) throw Error('Sector unavailable');
  const start=timing.sectors.slice(0,sector-1).reduce((a,b)=>a+b,0);
  const length=timing.sectors[sector-1];
  const samples=record.samples.filter(p=>{
    const ms=p.t*1000;
    return ms>=start-1e-7 && (sector===3?ms<=start+length+1e-7:ms<start+length-1e-7);
  }).map(p=>({...p,t:Math.max(0,(p.t*1000-start)/1000)}));
  return {...record,samples,duration:length/1000,offset:start/1000};
}

// Hold each measured input only until the next nearby sample.
export function inputRuns(samples) {
  const runs=[];
  for (let i=1;i<samples.length;i++) {
    const a=samples[i-1],b=samples[i];
    if (b.t-a.t>1 || b.t<=a.t || a.brake==null) continue;
    const kind=a.brake>0?'Brake':a.throttle==null?null:a.throttle>=95?'Full throttle':
      a.throttle===0?'Coast':'Partial throttle';
    if (!kind) continue;
    const last=runs.at(-1);
    if (last?.kind===kind && last.end===a.t) last.end=b.t;
    else runs.push({start:a.t,end:b.t,kind});
  }
  return runs;
}

// Timing uses the same bounded intervals as the input strip. Speed extrema
// use only positive-brake samples, excluding the release or gap boundary.
export function brakeIntervals(samples,runs=inputRuns(samples)) {
  const byTime=new Map(samples.map((p,i)=>[p.t,i]));
  return runs.filter(run=>run.kind==='Brake').map(({start,end})=>{
    const i=byTime.get(start), j=byTime.get(end);
    const speeds=samples.slice(i,j).map(p=>p.speed).filter(Number.isFinite);
    return {start,end,entry:samples[i].speed,minimum:speeds.length?Math.min(...speeds):null,
      bounded:i>0 && samples[i-1].brake===0 && start-samples[i-1].t<=1 && samples[j].brake===0};
  });
}
