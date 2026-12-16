import test from 'node:test';
import assert from 'node:assert/strict';
import {profiles,metrics} from '../src/utils/driverProfiles.mjs';
const s=(id,rows)=>({event:{event_id:id,season:2025,round_number:1},results:rows});
test('same code different names stay separate',()=>assert.equal(profiles([s('a',[{full_name:'A B',driver_code:'ABC'},{full_name:'C D',driver_code:'ABC'}])]).length,2));
test('deduplicates races and merges normalized names',()=>{const a=s('a',[{full_name:'A B',finish_position:1,points:25}]);const b=s('b',[{full_name:'a b',finish_position:2,points:18}]);const [d]=profiles([a,a,b]);assert.equal(d.entries,2);assert.equal(d.points,43);assert.equal(d.podiums,2);});
test('unknown points remain unknown',()=>assert.equal(metrics([{points:null}]).points,null));
