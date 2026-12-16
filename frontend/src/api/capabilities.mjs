// Delivery metadata travels with the checked event inventory. A bare build
// serves analytics only. Development is the sole local research profile.
export function withCapabilities(events, manifest, local = false) {
  const complete = events.filter(e => e.session_name === 'Race' &&
    Number.isInteger(e.result_count) && e.result_count > 0 &&
    Number.isInteger(e.season) && e.season >= 1950 && e.season <= 2200 &&
    e.event_id === `${e.season}-${String(e.round_number).padStart(2,'0')}-race`);
  const latest = Math.max(...complete.map(e => e.season));
  const seasons = Number.isFinite(latest) ? [latest - 1, latest] : [];
  const delivery = manifest.delivery;
  const review = delivery?.profile === 'review';
  const eligible = new Set(complete.filter(e => review || local || seasons.includes(e.season))
    .map(e => e.event_id));
  const valid = delivery?.version === 1 && delivery.snapshot_id === manifest.snapshot_id &&
    (review || (delivery.profile === 'public' && seasons.length === 2 &&
      JSON.stringify(delivery.seasons) === JSON.stringify(seasons))) &&
    ['telemetry','replay'].every(k => Array.isArray(delivery[k]) &&
      delivery[k].every(id => eligible.has(id)) && new Set(delivery[k]).size === delivery[k].length);
  return events.map(event => {
    const allowed = eligible.has(event.event_id);
    const has = key => allowed && (local || (valid && delivery[key].includes(event.event_id)));
    const reason = !local && delivery !== undefined && !valid ? 'Invalid or stale delivery index.' :
      !local && !review && !allowed && seasons.length ? `Public recordings cover ${seasons.join(' and ')}.` :
      review ? 'This recording was not selected for private review.' :
      'This build has no verified recording for that view.';
    return {...event, capabilities: {replay:has('replay'), telemetry:has('telemetry'), reason}};
  });
}

export function permits(event, view) {
  return !['telemetry','replay'].includes(view) || event?.capabilities?.[view] === true;
}

export function requireRecording(event, view) {
  if (!permits(event, view)) throw Error(event?.capabilities?.reason || 'Recording unavailable.');
}
