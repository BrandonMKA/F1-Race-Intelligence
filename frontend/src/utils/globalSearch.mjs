const normalize = value => String(value ?? '').normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
export function searchIndex(events) {
  const entries = [
    { id: 'research', title: 'Research', detail: 'Cross-season comparisons and notebook',kind:'Workspace',to:'/research',keywords:'notes pinned favorites research compare'},
    { id: 'circuits', title: 'Circuits', detail: 'Track geometry and historical race laps', kind: 'Workspace', to: '/circuits', keywords: 'track circuit venue map fastest lap' },
    { id: 'constructors', title: 'Constructors', detail: 'Team history and teammate comparisons', kind: 'Workspace', to: '/constructors', keywords: 'teams constructor history performance' },
    { id: 'drivers', title: 'Driver profiles', detail: 'Archived career records', kind: 'Workspace', to: '/drivers', keywords: 'driver career profiles results' },
    { id: 'home', title: 'Overview', detail: 'Homepage and race discovery', kind: 'Workspace', to: '/', keywords: 'home archive dashboard search' },
    { id: 'operations', title: 'Data operations', detail: 'Snapshot coverage and storage', kind: 'Workspace', to: '/operations', keywords: 'data quality manifest coverage' },
  ];
  const seen = new Set();
  const valid = events.filter(e => /^\d{4}-\d{2,3}-race$/.test(e.event_id) && String(e.season) === e.event_id.slice(0, 4));
  const seasons = [...new Set(valid.map(e => Number(e.season)))].sort((a,b) => b-a);
  for (const year of seasons) entries.push({id:`season-${year}`,title:`${year} Season`,detail:'Championship and race archive',kind:'Season',to:`/seasons/${year}`,keywords:'standings constructor driver season explorer championship'});
  for (const e of [...valid].sort((a,b) => b.season-a.season || b.round_number-a.round_number)) {
    if (seen.has(e.event_id)) continue;
    seen.add(e.event_id);
    entries.push({id:e.event_id,title:e.event_name || e.event_id,detail:`${e.season} · Round ${e.round_number}`,kind:'Race',to:`/seasons/${e.season}/races/${e.event_id}`,keywords:`${e.event_id} r${e.round_number} r${String(e.round_number).padStart(2,'0')} ${e.capabilities?.telemetry?'telemetry':''} ${e.capabilities?.replay?'replay':''} strategy pace predictions`});
  }
  return entries;
}
export function searchEntries(entries, query, limit=12) {
  const q = normalize(query);
  if (!q) return entries.slice(0,limit);
  const words=q.split(' ');
  return entries.map((entry, index) => {
    const title=normalize(entry.title), detail=normalize(entry.detail), text=normalize(`${entry.title} ${entry.detail} ${entry.kind} ${entry.keywords}`);
    if (!words.every(word => text.includes(word))) return null;
    const score=(title===q?100:0)+(title.startsWith(q)?40:0)+words.reduce((sum, word)=>sum+(title.includes(word)?12:detail.includes(word)?5:1),0);
    return {entry,index,score};
  }).filter(Boolean).sort((a,b)=>b.score-a.score||a.index-b.index).slice(0,limit).map(x=>x.entry);
}

// Arrow navigation follows actual link focus, not a stale hover selection.
export function nextSearchFocus(count, current, key) {
  if (!Number.isInteger(count) || count < 1 || !['ArrowDown','ArrowUp'].includes(key)) return null;
  if (!Number.isInteger(current) || current < 0 || current >= count) return key==='ArrowDown'?0:count-1;
  return (current+(key==='ArrowDown'?1:-1)+count)%count;
}
