import { readdir, stat } from 'node:fs/promises';
import { join } from 'node:path';
export function budget(bytes) {
  if (bytes >= 500_000_000) throw Error('Build reached the 500 MB cutoff');
  return bytes >= 350_000_000 ? 'warning' : bytes > 250_000_000 ? 'above target' : 'within target';
}
export default function buildBudget() {
  return {
    name: 'build-budget',
    apply: 'build',
    async writeBundle({ dir }) {
      let bytes = 0;
      for (const name of await readdir(dir, { recursive: true })) {
        if (/(^|\/)(?:telemetry-packed|telemetry-local|\.review|local-data)(\/|$)/.test(name))
          throw Error('Private archive directory in build');
        const entry = await stat(join(dir, name));
        if (entry.isFile()) bytes += entry.size;
      }
      const label = budget(bytes);
      const message = 'Build including static files · ' + (bytes / 1e6).toFixed(2) + ' MB · ' + label;
      if (label === 'warning') this.warn(message);
      else console.log(message);
    },
  };
}
