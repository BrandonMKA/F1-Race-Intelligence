import {createReadStream} from 'node:fs';
import {readdir,stat} from 'node:fs/promises';
import {resolve} from 'node:path';
export default function localReplayPlugin(){
  return {name:'local-packed-race-data',configureServer(server){
    server.middlewares.use(async(req,res,next)=>{
      const pathname=(req.url||'').split('?')[0];
      if (pathname === '/track-index.json') {
        const root = resolve(server.config.root, 'telemetry-packed');
        const ids = (await readdir(root).catch(() => [])).filter(id => /^\d{4}-\d{2,3}-race$/.test(id));
        const available = await Promise.all(ids.map(async id =>
          (await stat(resolve(root,id,'circuit-manifest.pack')).catch(() => null))?.isFile() ? id : null
        ));
        res.setHeader('Content-Type','application/json');
        res.setHeader('Cache-Control','no-store');
        res.end(JSON.stringify(available.filter(Boolean)));
        return;
      }
      const match=pathname.match(/(?:^|\/)telemetry-packed\/(\d{4}-\d{2,3}-race)\/((?:circuit-(?:manifest|\d+-[A-Z0-9]{3})|[A-Z0-9]{3}-\d+)\.pack)$/);
      if(!match)return next();
      const path=resolve(server.config.root,'telemetry-packed',match[1],match[2]);
      try{const info=await stat(path);if(!info.isFile())throw Error('Not a file');res.setHeader('Content-Type','application/octet-stream');res.setHeader('Content-Length',info.size);res.setHeader('Cache-Control','no-store');const stream=createReadStream(path);stream.on('error',()=>res.destroy());stream.pipe(res);}catch{res.statusCode=404;res.end('Local packed data unavailable');}
    });
  }};
}
