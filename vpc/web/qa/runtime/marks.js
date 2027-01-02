// Which handler ran and which elements were drawn, for the visual check. The page gets no attribute and no element from it.
export const qa = (globalThis.__qa ??= { ran: kept(), seen: new Set(), made: new WeakMap() });

// A press that loads the page anew ("Load again") would take what ran with it: it is kept over the load, in the same order.
function kept() {
  try {
    globalThis.addEventListener('pagehide', () => { try { sessionStorage.setItem('qa.ran', JSON.stringify(globalThis.__qa.ran)); } catch { /* full or shut */ } });
    return JSON.parse(sessionStorage.getItem('qa.ran') ?? '[]');
  } catch {
    return [];
  }
}

const wrappers = new WeakMap();           // handler -> (key -> wrapper): the same pair gives the same function, so memo and effects hold
const listeners = new WeakMap();          // listener -> (event -> wrapper): removeEventListener has to find what addEventListener got

function wrap(fn, keys) {
  const out = function (...args) { qa.ran.push(...out.__qa.filter((key) => keys.has(key))); return fn.apply(this, args); };
  out.__qa = [...keys, ...(fn.__qa ?? [])];
  return out;
}

export function at(fn, key) {
  if (typeof fn !== 'function') return fn;
  const known = wrappers.get(fn) ?? wrappers.set(fn, new Map()).get(fn);
  return known.get(key) ?? known.set(key, wrap(fn, new Set([key]))).get(key);
}

export function on(fn, event, key) {
  if (typeof fn !== 'function') return fn;
  const known = listeners.get(fn) ?? listeners.set(fn, new Map()).get(fn);
  let entry = known.get(event);
  if (!entry) {
    const keys = new Set();
    entry = { keys, out: wrap(fn, keys) };
    known.set(event, entry);
  }
  entry.keys.add(key);
  if (!entry.out.__qa.includes(key)) entry.out.__qa.unshift(key);
  return entry.out;
}

export const off = (fn, event) => listeners.get(fn)?.get(event)?.out ?? fn;
