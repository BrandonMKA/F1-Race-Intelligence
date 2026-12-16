export function expandDelivery(record) {
  if (!Object.hasOwn(record, 'delta')) return record;
  const {delta, columns, ...metadata} = record;
  if (delta !== 'ms-xy-v1' || !Array.isArray(columns?.t)) throw Error('Unknown delivery codec');
  const decoded = {...columns};
  for (const key of ['t','x','y']) {
    if (!(key in columns)) continue;
    const values = columns[key];
    if (!Array.isArray(values) || values.length > 20000) throw Error('Invalid delivery column');
    let sum = 0;
    decoded[key] = values.map(n => {
      if (!Number.isSafeInteger(n) || !Number.isSafeInteger(sum += n)) throw Error('Invalid difference');
      return key === 't' ? sum / 1000 : sum;
    });
  }
  return {...metadata,columns:decoded};
}

export async function inflate(response, limit) {
  const reader = response.body.pipeThrough(new DecompressionStream('gzip')).getReader();
  const chunks = [];
  let size = 0;
  for (;;) {
    const {value,done} = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > limit) {
      await reader.cancel();
      throw Error('Decoded partition exceeds budget');
    }
    chunks.push(value);
  }
  return new Blob(chunks).arrayBuffer();
}

export async function recording(response) {
  return expandDelivery(JSON.parse(new TextDecoder().decode(await inflate(response,16_000_000))));
}
