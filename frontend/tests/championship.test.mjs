import test from 'node:test';
import assert from 'node:assert/strict';
import { championshipArchive, archiveSeries, projectPoints } from '../src/utils/championship.mjs';
const result=(driver_code,constructor_name,points)=>({driver_code,constructor_name,points});
const race=(round,results,season=2026)=>({event:{season,round_number:round,result_count:results.length},results});
const r1=race(1,[result('A','X',25),result('B','Y',18)]);
const r3=race(3,[result('A','Y',10),result('B','Y',25)]);
test('archive sorts rounds, preserves gaps, and attributes team points to each race',()=>{
 const a=championshipArchive([r3,r1],2026);
 assert.deepEqual(a.missing,[2]);assert.equal(a.lastRound,3);assert.equal(a.drivers.find(d=>d.key==='A').points,35);assert.equal(a.teams.find(t=>t.key==='Y').points,53);
 assert.deepEqual(archiveSeries(a,'drivers','A').map(p=>p.points),[25,null,35]);
});
test('rejects duplicate rounds and mixed seasons',()=>{
 assert.throws(()=>championshipArchive([r1,r1],2026));assert.throws(()=>championshipArchive([race(1,[result('A','X',1)],2025)],2026));
});
test('rejects missing points and duplicated driver codes',()=>{
 assert.throws(()=>championshipArchive([race(1,[result('A','X',null)])],2026));assert.throws(()=>championshipArchive([race(1,[result('A','X',1),result('A','Y',2)])],2026));
});
test('scenario includes starting points, ties and crossover without countback',()=>{
 const p=projectPoints(100,90,2,10,15);assert.deepEqual(p.steps[0],{round:0,a:100,b:90});assert.equal(p.delta,0);assert.equal(projectPoints(100,90,3,10,15).delta,-5);
});
test('zero rounds and fractional points are supported',()=>{
 assert.deepEqual(projectPoints(2.5,1,0,0,1).end,{round:0,a:2.5,b:1});assert.equal(projectPoints(0,0,3,.5,0).delta,1.5);
});
test('rejects invalid assumptions',()=>{
 for(const args of [[0,0,-1,1,2],[0,0,25,1,2],[0,0,1,-1,2],[0,0,1,101,2],[0,0,1,NaN,2]])assert.throws(()=>projectPoints(...args));
});
