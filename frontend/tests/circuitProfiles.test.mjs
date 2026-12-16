import test from 'node:test';import assert from 'node:assert/strict';import {venues,fastest,coordinates,segments} from '../src/utils/circuitProfiles.mjs';
test('groups recorded names and deduplicates events',()=>{const e={event_id:'a',event_name:'Monaco',season:2024};assert.equal(venues([e,e,{...e,event_id:'b',season:2025}])[0].events[0].event_id,'b');assert.equal(venues([e,e])[0].events.length,1);});
test('fastest observed valid lap only',()=>assert.equal(fastest({analytics:{fastest_laps:[{lap_time_ms:null},{lap_time_ms:90000},{lap_time_ms:80000}]}}).lap_time_ms,80000));
test('no lines across gaps',()=>{const p=[{t:0,x:1,y:1},{t:.5,x:2,y:2},{t:3,x:2,y:2}];assert.equal(segments(p).length,1);});
test('reject partition identity mismatch',()=>assert.throws(()=>coordinates({event_id:'wrong'},{event_id:'a'},{index:0},'LEC')));

import {findPass, fitTrack, recordedWindows} from '../src/utils/circuitProfiles.mjs';

const bounds=[-100,-100,100,100];
const loop=Array.from({length:161},(_,i)=>({
  t:i/2, x:100*Math.cos(i*Math.PI/80), y:100*Math.sin(i*Math.PI/80)
}));

test('pass extraction retains measured endpoints and excludes incomplete, parked and broken paths',()=>{
  const pass=findPass(loop,bounds);
  assert.equal(pass[0],loop[0]);
  assert.equal(pass.at(-1),loop.at(-1));
  assert.equal(findPass(loop.slice(15),bounds),null);
  assert.equal(findPass(loop.map(p=>({...p,x:1,y:2})),bounds),null);
  assert.equal(findPass(loop.filter(p=>p.t<21||p.t>23),bounds),null);
  assert.equal(findPass(loop.map(p=>p.t===30?{...p,x:90}:p),bounds),null);
  assert.equal(findPass([...loop,...loop.slice(1).map(p=>({...p,t:p.t+80}))],bounds).length,161);
});

test('projection fits portrait and landscape without changing relative distances',()=>{
  const points=loop.map(p=>({...p,y:p.y*3}));
  for (const [w,h] of [[350,500],[1100,480]]) {
    const fit=fitTrack(points,w,h);
    assert.ok(fit.scale>=fitTrack(points,w,h,false).scale);
    for (const p of points) {
      const [x,y]=fit.project(p);
      assert.ok(x>0&&x<w&&y>0&&y<h);
      assert.ok(Math.abs(Math.hypot(x-w/2,y-h/2)-Math.hypot(p.x,p.y)*fit.scale)<1e-6);
    }
  }
});

test('only well-formed recorded windows are selectable during incremental acquisition',()=>{
  const w={index:0,offset:0,duration:300,ready:['VER']};
  const m={session_key:123,start:'2026-01-01T00:00:00Z',bounds,duration:910,window:300,windows:[w]};
  assert.deepEqual(recordedWindows(m),[w]);
  assert.deepEqual(recordedWindows({...m,windows:[{...w,ready:['../']}]}),[]);
  assert.throws(()=>recordedWindows({...m,bounds:null}));
});

test('reject stale, zero or nonmonotonic observations',()=>{
  const m={session_key:1,event_id:'test',race_digest:'abc',start:'start'};
  const w={index:0,offset:0,duration:300};
  const v={...m,...w,code:'VER',columns:{t:[1,2],x:[1,2],y:[1,2]}};
  assert.equal(coordinates(v,m,w,'VER').length,2);
  assert.throws(()=>coordinates({...v,session_key:2},m,w,'VER'));
  assert.throws(()=>coordinates({...v,columns:{...v.columns,t:[1,1]}},m,w,'VER'));
  assert.throws(()=>coordinates({...v,columns:{t:[1],x:[0],y:[0]}},m,w,'VER'));
});
