import test from 'node:test';
import assert from 'node:assert/strict';
import {validateTrace,sameSession,lapTiming,sectorTrace,inputRuns,brakeIntervals} from '../src/utils/lapClock.mjs';

const event={event_id:'2026-23-race',digest:'abc'};
const driver={driver_code:'VER',driver_number:3};
const row={driver_code:'VER',lap_number:5,lap_time_ms:5000,sector_1_ms:1100,sector_2_ms:1900,sector_3_ms:2000};
const sample=t=>({t,speed:123,brake:0,throttle:null,n_gear:4,rpm:7500});
const trace={schema_version:1,event_id:event.event_id,race_digest:event.digest,session_key:123,
  ...driver,lap:5,source:'OpenF1 car_data',duration:5,samples:[0,1,1.1,1.6,2,3,4,5].map(sample)};
const validate=r=>validateTrace(r,event,driver,5);

test('accept elapsed-only records without inferring wall time',()=>{
  assert.equal(validate(trace),trace);
  assert.equal(trace.start,undefined);
  assert.equal(sameSession([trace,{...trace,driver_number:81}]),true);
  assert.equal(sameSession([trace,{...trace,driver_number:81,session_key:455}]),false);
  assert.equal(sameSession([trace,trace]),false);
});

test('reject identity drift, malformed clocks and impossible signals',()=>{
  for (const patch of [{session_key:null},{race_digest:'old'},{event_id:'wrong'},{driver_number:81},
    {driver_code:'PIA'},{lap:4},{duration:301},{duration:4},{samples:[]},
    {samples:[sample(1),sample(1)]},{samples:[sample(-1)]},{samples:[sample(1),sample(.5)]}])
    assert.throws(()=>validate({...trace,...patch}));
  for (const patch of [{n_gear:1.2},{throttle:101},{speed:-2},{speed:null},{rpm:26000},{brake:true},{t:NaN}])
    assert.throws(()=>validate({...trace,samples:[{...sample(1),...patch}]}));
});

test('require a unique timed lap and exact millisecond sum before sector slicing',()=>{
  for (const rows of [[],[row,row],[{...row,sector_2_ms:null}],[{...row,sector_1_ms:1099}],[{...row,driver_code:'PIA'}]]) {
    const timing=lapTiming(rows,'VER',5,trace);
    assert.ok(timing.issue);
    assert.throws(()=>sectorTrace(trace,timing,1));
  }
  assert.ok(lapTiming([row],'VER',5,{...trace,duration:5.001}).issue);
  assert.ok(lapTiming([row],'VER',5,{...trace,lap:6}).issue);
});

test('sector clipping uses driver-specific offsets, assigns boundaries once and retains the final sample',()=>{
  const timing=lapTiming([row],'VER',5,trace);
  const all=[1,2,3].map(i=>sectorTrace(trace,timing,i));
  assert.deepEqual(all.map(s=>s.offset),[0,1.1,3]);
  assert.deepEqual(all.map(s=>s.duration),[1.1,1.9,2]);
  assert.deepEqual(all[1].samples.map(p=>p.t),[0,.5,.9]);
  assert.deepEqual(all[2].samples.map(p=>p.t),[0,1,2]);
  assert.equal(all.flatMap(s=>s.samples).length,trace.samples.length);
  assert.equal(sectorTrace(trace,timing,0).samples,trace.samples);
  assert.equal(sectorTrace(trace,{sectors:[1200,1800,2000]},2).offset,1.2);
});

test('inputs merge adjacent intervals, prioritize brake and leave gaps, nulls and tails empty',()=>{
  const runs=inputRuns([[0,100,100],[.25,0,100],[.5,95,0],[1,0,0],[1.5,40,0],[2,null,0],
    [2.5,90,null],[3,100,0],[4.5,99,0],[5,0,0]].map(([t,throttle,brake])=>({t,throttle,brake})));
  assert.deepEqual(runs.map(r=>[r.start,r.end,r.kind]),[
    [0,.5,'Brake'],[.5,1,'Full throttle'],[1,1.5,'Coast'],[1.5,2,'Partial throttle'],[4.5,5,'Full throttle']
  ]);
});

test('braking register excludes release speeds and marks truncation on either side',()=>{
  const samples=[[0,100,150],[.2,0,130],[.4,100,120],[.6,100,100],[.8,0,90],
    [2,100,null],[2.2,100,70],[4,0,10]].map(([t,brake,speed])=>({t,brake,speed}));
  assert.deepEqual(brakeIntervals(samples),[
    {start:0,end:.2,entry:150,minimum:150,bounded:false},
    {start:.4,end:.8,entry:120,minimum:100,bounded:true},
    {start:2,end:2.2,entry:null,minimum:null,bounded:false}
  ]);
});

test('the same driver can use another number in a different race', () => {
  const race = {...event, event_id:'2025-02-race', digest:'prior', entry_session_key:9998};
  const prior = {...trace, event_id:race.event_id, race_digest:race.digest, session_key:9998, driver_number:1};
  const entry = {...driver, driver_number:1};
  assert.equal(validateTrace(prior,race,entry,5),prior);
  assert.throws(() => validateTrace(prior,race,driver,5));
  assert.throws(() => validateTrace(prior,race,{...driver,driver_number:null},5));
  assert.throws(() => validateTrace({...prior,session_key:123},race,entry,5));
  assert.equal(validate(trace),trace);
});
