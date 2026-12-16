import {test} from 'node:test';
import assert from 'node:assert/strict';
import {gzipSync} from 'node:zlib';
import {expandDelivery, recording, inflate} from '../src/api/deliveryCodec.mjs';
import {checkedJSON} from '../src/api/snapshotCache.mjs';
import {createHash} from 'node:crypto';

test('staged and local recording formats preserve samples and omissions',async()=>{
  const raw = {columns:{t:[0.074,0.454,0.894],x:[504,504,508],y:[3767,3769,3778],speed:[null,0,1]}};
  const compact = {delta:'ms-xy-v1',columns:{t:[74,380,440],x:[504,0,4],y:[3767,2,9],speed:[null,0,1]}};
  for (const value of [raw,compact]) {
    const response = new Response(gzipSync(JSON.stringify(value)));
    assert.deepEqual(await recording(response),raw);
  }
  assert.throws(()=>expandDelivery({...compact,delta:'unknown'}));
  assert.throws(()=>expandDelivery({...compact,columns:{t:[1,0.5]}}));
});

test('compressed historical partitions retain the source integrity contract',async()=>{
  const data=Buffer.from('[{"sector_1_ms":null,"pit_out":false}]');
  const meta={bytes:data.length,sha256:createHash('sha256').update(data).digest('hex')};
  const response=()=>new Response(gzipSync(data));
  const decoded=await inflate(response(),data.length);
  assert.deepEqual(await checkedJSON(decoded,meta),JSON.parse(data));
  await assert.rejects(inflate(response(),data.length-1),/budget/);
  await assert.rejects(checkedJSON(decoded,{...meta,sha256:'0'.repeat(64)}),/checksum/);
});
