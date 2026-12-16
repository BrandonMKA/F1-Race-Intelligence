import { recording } from '../api/deliveryCodec.mjs';
import { requireRecording } from '../api/capabilities.mjs';
const keys = ['t','speed','throttle','brake','n_gear','rpm'];
export function expandColumns(record) {
  const { encoding, columns, ...metadata } = record;
  if (encoding !== 'columns-v1' || !columns || Object.keys(columns).length !== keys.length || !keys.every(k=>Array.isArray(columns[k]))) throw new Error('Invalid telemetry encoding');
  const n=columns.t.length;
  if (!n || n>20000 || !keys.every(k=>columns[k].length===n)) throw new Error('Invalid telemetry column lengths');
  let previous=-1;
  const samples=Array.from({length:n},(_,i)=>{
    const row=Object.fromEntries(keys.map(k=>[k,columns[k][i]]));
    if (!Number.isFinite(row.t)||row.t<=previous||row.t<0||row.t>metadata.duration||keys.slice(1).some(k=>row[k]!==null&&!Number.isFinite(row[k]))) throw new Error('Invalid telemetry sample');
    previous=row.t; return row;
  });
  return {...metadata,samples};
}
export async function loadPackedTrace(base,event,code,lap) {
  requireRecording(event, 'telemetry');
  const response=await fetch(`${base}telemetry-packed/${event.event_id}/${code}-${lap}.pack`,{cache:'no-store'});
  if (!response.ok || !response.body || response.headers.get('content-type')?.includes('text/html')) throw new Error('Packed trace unavailable');
  return expandColumns(await recording(response));
}
