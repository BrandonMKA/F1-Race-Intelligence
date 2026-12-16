import test from 'node:test';
import assert from 'node:assert/strict';
import { archiveTotals, seasonList } from '../src/utils/seasonStats.mjs';
test('season index unique and descending',()=>assert.deepEqual(seasonList([{season:2025},{season:2026},{season:2025}]),[2026,2025]));
test('archive sums results by driver and race constructor',()=>{const totals=archiveTotals([{results:[{driver_code:'ABC',points:25,finish_position:1,constructor_name:'A'}]},{results:[{driver_code:'ABC',points:18,finish_position:2,constructor_name:'B'}]}]);assert.equal(totals.drivers[0].points,43);assert.equal(totals.drivers[0].wins,1);assert.equal(totals.teams.length,2)});
test('missing points not coerced to numeric values',()=>assert.equal(archiveTotals([{results:[{driver_code:'ABC',points:null}]}]).drivers[0].points,0));
