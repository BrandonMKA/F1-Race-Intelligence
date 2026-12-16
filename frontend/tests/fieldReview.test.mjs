import test from 'node:test';
import assert from 'node:assert/strict';
import {gridChanges,positionLabel,roundResults,tireBreakdown} from '../src/utils/fieldReview.mjs';

test('round columns remain aligned across archive gaps and missing drivers',()=>{
  const race=(round_number,driver_code)=>({event:{round_number},results:[{driver_code,finish_position:1}]});
  const rounds=roundResults([race(3,'NOR'),race(1,'VER')]);
  assert.equal(rounds.length,3);
  assert.equal(rounds[0].drivers.get('VER').finish_position,1);
  assert.equal(rounds[1],null);
  assert.equal(rounds[2].drivers.has('VER'),false);
  assert.equal(positionLabel(null),'—');
  assert.equal(positionLabel(0),'—');
  assert.equal(positionLabel(2),'P2');
});

test('grid changes retain losses and exclude absent grid and finish ranks',()=>{
  const rows=[[1,5],[0,2],[null,3],[5,null],[6,1],[4,4]].map(([grid_position,finish_position])=>({grid_position,finish_position}));
  assert.deepEqual(gridChanges(rows).map(r=>r.change),[5,0,-4]);
  assert.equal(rows[0].grid_position,1);
});

test('historic tires remain distinct, unknowns count once and arcs sum to one circle',()=>{
  const parts=tireBreakdown(['Soft','SUPERSOFT','soft',null,'?','ULTRASOFT'].map(compound=>({compound})));
  assert.deepEqual(parts.map(p=>[p.name,p.count]),[['SOFT',2],['SUPERSOFT',1],['UNKNOWN',2],['ULTRASOFT',1]]);
  assert.ok(Math.abs(parts.at(-1).start+parts.at(-1).length-100)<1e-8);
  assert.deepEqual(tireBreakdown([]),[]);
});
