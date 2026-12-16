import test from 'node:test';
import assert from 'node:assert/strict';
import {searchIndex,searchEntries,nextSearchFocus} from '../src/utils/globalSearch.mjs';
const events=[{event_id:'2024-08-race',season:2024,round_number:8,event_name:'Monaco Grand Prix'},{event_id:'2025-01-race',season:2025,round_number:1,event_name:'São Paulo Grand Prix'}];
const entries=searchIndex(events);
test('search name and year, accents and padded round',()=>{assert.equal(searchEntries(entries,'monaco 2024')[0].to,'/seasons/2024/races/2024-08-race');assert.equal(searchEntries(entries,'sao paulo')[0].id,'2025-01-race');assert.equal(searchEntries(entries,'r08')[0].id,'2024-08-race')});
test('workspace and season routes',()=>{assert.equal(searchEntries(entries,'data coverage')[0].to,'/operations');assert.equal(searchEntries(entries,'2025 season')[0].to,'/seasons/2025')});
test('deduplicates and rejects invalid event identifiers',()=>{const rows=searchIndex([...events,events[0],{...events[0],event_id:'bad'}]);assert.equal(rows.filter(e=>e.kind==='Race').length,2)});
test('empty and bounded results',()=>{assert.equal(searchEntries(entries,'',2).length,2);assert.deepEqual(searchEntries(entries,'unmatched'),[])});

test('keyboard starts at first or last result and wraps from actual focus',()=>{
  assert.equal(nextSearchFocus(4,null,'ArrowDown'),0);
  assert.equal(nextSearchFocus(4,null,'ArrowUp'),3);
  assert.equal(nextSearchFocus(4,3,'ArrowDown'),0);
  assert.equal(nextSearchFocus(4,0,'ArrowUp'),3);
  assert.equal(nextSearchFocus(4,1,'ArrowDown'),2);
  assert.equal(nextSearchFocus(0,null,'ArrowDown'),null);
  assert.equal(nextSearchFocus(1,0,'ArrowUp'),0);
  assert.equal(nextSearchFocus(4,8,'ArrowUp'),3);
  assert.equal(nextSearchFocus(4,0,'Enter'),null);
});
