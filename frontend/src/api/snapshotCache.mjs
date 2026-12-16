// Keep validated summaries in memory only. Limits apply to source bytes, not JS heap size.
export function summaryCache(maxItems = 256, maxBytes = 12_000_000) {
  const items = new Map();
  let used = 0;
  function remove(key) {
    const hit = items.get(key);
    if (hit) {
      used -= hit.bytes;
      items.delete(key);
    }
  }
  return {
    get(key) {
      const hit = items.get(key);
      if (hit) {
        items.delete(key);
        items.set(key, hit);
      }
      return hit?.value;
    },
    put(key, value, bytes) {
      if (!Number.isSafeInteger(bytes) || bytes < 0 || bytes > maxBytes) return;
      remove(key);
      while (items.size && (items.size >= maxItems || used + bytes > maxBytes))
        remove(items.keys().next().value);
      items.set(key, { value, bytes });
      used += bytes;
    },
  };
}

export async function checkedJSON(bytes, meta) {
  if (!meta || bytes.byteLength !== meta.bytes || !/^[a-f0-9]{64}$/.test(meta.sha256))
    throw new Error('Snapshot partition size or metadata mismatch.');
  if (!globalThis.crypto?.subtle) throw new Error('Snapshot verification requires HTTPS or localhost.');
  const hash = await crypto.subtle.digest('SHA-256', bytes);
  const hex = Array.from(new Uint8Array(hash), (n) => n.toString(16).padStart(2, '0')).join('');
  if (hex !== meta.sha256)
    throw new Error('Snapshot partition checksum mismatch. Reload to check for a newer snapshot.');
  return JSON.parse(new TextDecoder().decode(bytes));
}
