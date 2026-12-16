import { inflate } from './deliveryCodec.mjs';
import { withCapabilities } from './capabilities.mjs';
import { adaptRace } from './snapshotAdapter.js';
import { checkedJSON, summaryCache } from './snapshotCache.mjs';

const base = new URL(import.meta.env.BASE_URL + 'data/', window.location.href);
const cache = summaryCache();
let indexPromise;
async function json(path, signal, manifest) {
  const compressed = path.endsWith('/laps.json') && manifest?.delivery?.laps === 'gzip-v1';
  const file = compressed ? path.replace(/laps\.json$/, 'laps.bin') : path;
  const response = await fetch(new URL(file, base), { signal, cache: 'no-cache' });
  if (!response.ok)
    throw new Error('Snapshot unavailable (' + response.status + '). Prepare local data first.');
  if (!manifest) return response.json();
  const meta = manifest.files[path];
  const bytes = compressed ? await inflate(response, Math.min(meta.bytes, 16_000_000)) : await response.arrayBuffer();
  const value = await checkedJSON(bytes, meta);
  signal?.throwIfAborted();
  return value;
}
async function index() {
  if (!indexPromise)
    indexPromise = (async () => {
      const manifest = await json('manifest.json');
      if (
        manifest.schema_version !== 1 ||
        !/^[a-f0-9]{64}$/.test(manifest.snapshot_id) ||
        !manifest.files
      )
        throw new Error('Unsupported snapshot manifest.');
      const rows = await json('events.json', undefined, manifest);
      if (!Array.isArray(rows) || rows.length !== manifest.race_count)
        throw new Error('Invalid event index.');
      const events = withCapabilities(rows, manifest, import.meta.env.DEV);
      const lookup = new Map(events.map((e) => [e.event_id, e]));
      if (lookup.size !== events.length) throw new Error('Duplicate race identifier.');
      return { events, lookup, manifest };
    })().catch((error) => {
      indexPromise = undefined;
      throw error;
    });
  return indexPromise;
}
export async function getEvents() {
  return (await index()).events;
}
export async function getManifest() {
  return (await index()).manifest;
}
async function raceIndex(id, signal) {
  const data = await index();
  signal?.throwIfAborted();
  if (!/^\d{4}-\d{2,3}-race$/.test(id) || !data.lookup.has(id)) throw new Error('Race not in snapshot.');
  return data;
}
export async function getRace(id, signal) {
  const { manifest } = await raceIndex(id, signal);
  const [summary, laps] = await Promise.all([
    getRaceSummary(id, signal),
    json('races/' + id + '/laps.json', signal, manifest),
  ]);
  return adaptRace(summary, laps);
}
export async function getRaceSummary(id, signal) {
  const { manifest, lookup } = await raceIndex(id, signal);
  const path = 'races/' + id + '/summary.json';
  const key = manifest.snapshot_id + '/' + path;
  const hit = cache.get(key);
  if (hit) return hit;
  const summary = await json(path, signal, manifest);
  const event = lookup.get(id);
  if (
    summary.event?.event_id !== id ||
    summary.event.digest !== event.digest ||
    !Array.isArray(summary.results) ||
    summary.results.length !== event.result_count
  )
    throw new Error('Invalid race summary.');
  summary.event = event;
  cache.put(key, summary, manifest.files[path].bytes);
  return summary;
}
