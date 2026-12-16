import { readFile, stat } from 'node:fs/promises';
import { resolve } from 'node:path';
import { createReadStream } from 'node:fs';
import { createGzip } from 'node:zlib';
import { pipeline } from 'node:stream';
export default function reviewPlugin() {
  return {
    name: 'review-delivery',
    configureServer(server) {
      server.middlewares.use(async (req, res, next) => {
        const path = req.url?.split('?')[0];
        if (req.method !== 'GET') return next();
        if (path === '/archive-review.json') {
          try {
            const contents = await readFile(resolve(server.config.root, '../.review/audit.json'));
            res.setHeader('Cache-Control', 'no-store');
            res.setHeader('Content-Type', 'application/json');
            res.end(contents);
          } catch {
            res.statusCode = 404;
            res.end();
          }
          return;
        }
        if (
          !/^\/data\/(?:events|races\/\d{4}-\d{2,3}-race\/(?:summary|laps))\.json$/.test(path) ||
          !/(?:^|,\s*)gzip(?:,|$)/i.test(req.headers['accept-encoding'] ?? '')
        )
          return next();
        const file = resolve(server.config.root, 'public', '.' + path);
        const info = await stat(file).catch(() => null);
        if (!info?.isFile()) return next();
        res.setHeader('Content-Type', 'application/json');
        res.setHeader('Vary', 'Accept-Encoding');
        res.setHeader('Content-Encoding', 'gzip');
        res.setHeader('Cache-Control', 'no-cache');
        pipeline(createReadStream(file), createGzip({ level: 6 }), res, () => {});
      });
    },
  };
}
