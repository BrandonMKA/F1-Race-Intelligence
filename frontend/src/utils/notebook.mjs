const key = 'ri-research-v1';
export const blank = { pins: [], recent: [], comparisons: [], plans: [], notes: '' };
let cache;
export function notebook() {
  if (cache) return cache;
  try {
    const data = JSON.parse(localStorage.getItem(key));
    if (
      data &&
      ['pins', 'recent', 'comparisons', 'plans'].every((k) => Array.isArray(data[k])) &&
      typeof data.notes === 'string'
    )
      cache = data;
  } catch {
    /* Private browsing can disable storage. */
  }
  return cache ?? blank;
}
export function update(changes) {
  const next = { ...notebook(), ...changes };
  try {
    localStorage.setItem(key, JSON.stringify(next));
    cache = next;
    window.dispatchEvent(new Event('ri-notes'));
    return true;
  } catch {
    return false;
  }
}
export function subscribe(notify) {
  function sync(e) {
    if (e.key === key || e.key === null) {
      cache = null;
      notify();
    }
  }
  window.addEventListener('ri-notes', notify);
  window.addEventListener('storage', sync);
  return () => {
    window.removeEventListener('ri-notes', notify);
    window.removeEventListener('storage', sync);
  };
}
export function download(name, contents, type = 'application/json') {
  const url = URL.createObjectURL(new Blob([contents], { type }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
