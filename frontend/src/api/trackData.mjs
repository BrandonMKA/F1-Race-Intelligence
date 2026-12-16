import { recording } from '../api/deliveryCodec.mjs';
import { requireRecording } from '../api/capabilities.mjs';
import {coordinates, findPass, recordedWindows} from '../utils/circuitProfiles.mjs';

async function packed(event, name, signal) {
  requireRecording(event, 'replay');
  const response = await fetch(`${import.meta.env.BASE_URL}telemetry-packed/${event.event_id}/circuit-${name}.pack`, {signal,cache:'no-store'});
  if (!response.ok || !response.body || response.headers.get('content-type')?.includes('text/html'))
    throw Error('No coordinate file available for this race in this build.');
  const data = await recording(response);
  if (data.event_id !== event.event_id || !event.digest || data.race_digest !== event.digest || data.schema_version !== 1 ||
      (event.entry_session_key !== undefined && data.session_key !== event.entry_session_key))
    throw Error('Coordinate files do not match this snapshot.');
  return data;
}

export async function loadIndex(event, signal) {
  const manifest = await packed(event,'manifest',signal);
  const windows = recordedWindows(manifest);
  if (!windows.length) throw Error('No recorded windows available.');
  return {manifest,windows};
}

export async function loadPasses(event, manifest, w, signal) {
  const passes = [];
  let failed = 0;
  // Bound local reads while acquisition may still be writing later windows.
  for (let i=0; i<w.ready.length; i+=4) {
    signal.throwIfAborted();
    const batch = await Promise.allSettled(w.ready.slice(i,i+4).map(async code => {
      const data = await packed(event,`${w.index}-${code}`,signal);
      const windowPoints=coordinates(data,manifest,w,code);
      const points=findPass(windowPoints,manifest.bounds);
      return points && {code,points,windowPoints};
    }));
    for (const result of batch) {
      if (result.status === 'rejected') failed++;
      else if (result.value) passes.push(result.value);
    }
  }
  return {passes,failed};
}
