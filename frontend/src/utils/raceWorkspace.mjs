import { permits } from '../api/capabilities.mjs';

export const workspaces = [
  ['overview', 'Overview'], ['pace', 'Pace & sectors'], ['telemetry', 'Telemetry'],
  ['replay', 'Replay'], ['strategy', 'Strategy'], ['predictions', 'Predictions'],
];

export function resolveWorkspace(event, lapCount, view, legacyStrategy = false) {
  const available = workspaces.filter(([id]) => permits(event, id) &&
    (lapCount > 0 || !['pace', 'strategy'].includes(id)));
  const requested = legacyStrategy ? 'strategy' : (view || 'overview');
  if (available.some(([id]) => id === requested)) {
    return { available, workspace: requested, notice: '' };
  }
  const known = workspaces.find(([id]) => id === requested);
  const restricted = known && !permits(event, requested);
  const workspace = restricted && lapCount > 0 ? 'pace' : 'overview';
  const reason = restricted ? (event.capabilities?.reason || 'Recording unavailable.') :
    known ? 'Detailed lap records are unavailable for this race.' : 'This workspace does not exist.';
  return { available, workspace, notice: `${known?.[1] || 'Requested workspace'} unavailable. ${reason} Showing ${workspace === 'pace' ? 'pace and sector analysis' : 'race overview'} instead.` };
}
