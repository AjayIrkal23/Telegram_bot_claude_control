type Seen = { at: number; done: number; rate: number };
const seen = new Map<string, Seen>();
const STEP = 900;
const OLD = 20_000;

/** How fast something moves, in bytes a second, smoothed over some seconds. Asked at every draw with how far it is; 0 as long as nobody can say. */
export function rateOf(key: string, done: number, now = Date.now()): number {
  const last = seen.get(key);
  if (!last || done < last.done || now - last.at > OLD) { seen.set(key, { at: now, done, rate: 0 }); return 0; }
  if (now - last.at < STEP) return last.rate;
  const fresh = ((done - last.done) * 1000) / (now - last.at);
  const rate = last.rate ? last.rate * 0.7 + fresh * 0.3 : fresh;
  seen.set(key, { at: now, done, rate });
  if (seen.size > 500) seen.delete(seen.keys().next().value!);
  return rate;
}
