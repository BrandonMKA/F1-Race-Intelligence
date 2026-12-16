// Retrospective race-start forecast: prior archived race classifications only.
export function forecast(history, codes, decay = 1) {
  return codes.map(code => {
    const samples = history.flatMap((race, i) => {
      const row = race.results.find(r => r.driver_code === code);
      const n = race.results.length;
      return Number.isInteger(row?.finish_position) && row.finish_position >= 1 && row.finish_position <= n && n > 1
        ? [{ value: (row.finish_position - 1) / (n - 1), weight: decay ** (history.length - 1 - i) }] : [];
    });
    return { code, count: samples.length, score: samples.length >= 2 ? samples.reduce((s,r)=>s+r.value*r.weight,0)/samples.reduce((s,r)=>s+r.weight,0) : null };
  }).sort((a,b)=>(a.score??Infinity)-(b.score??Infinity)||a.code.localeCompare(b.code));
}
export function evaluate(history, decay, start, end) {
  let error=0, count=0;
  for(let i=start;i<end;i++) {
    const race=history[i];
    const predicted=forecast(history.slice(0,i),race.results.map(r=>r.driver_code),decay);
    for(const p of predicted) {
      const r=race.results.find(r=>r.driver_code===p.code), n=race.results.length;
      if(p.score===null||n<2||!Number.isInteger(r.finish_position)||r.finish_position<1||r.finish_position>n)continue;
      error+=Math.abs(p.score-(r.finish_position-1)/(n-1));count++;
    }
  }
  return { mae:count?error/count:null,count };
}
export function train(history,codes) {
  const split=Math.max(2,history.length-3);
  const candidates=[1,.85,.65].map(decay=>({decay,...evaluate(history,decay,2,split)}));
  const chosen=candidates.filter(c=>c.mae!==null).sort((a,b)=>a.mae-b.mae)[0]?.decay??1;
  return { decay:chosen, tuning:candidates, test:evaluate(history,chosen,split,history.length), baseline:evaluate(history,1,split,history.length), predictions:forecast(history,codes,chosen), split };
}
export function priorEvents(events,event) {
  return events.filter(e=>e.season===event.season&&e.round_number<event.round_number).sort((a,b)=>a.round_number-b.round_number).slice(-12);
}
