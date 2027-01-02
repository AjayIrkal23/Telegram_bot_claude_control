import type { SearchQuery } from '@codemirror/search';

/**
 * Nobody can stop an expression that never comes to an end, like (\w+\s?)+$ in a long comment: the page would stand still, with all that he has not saved in it. So it goes
 * through the text beside the page first, where it can be ended.
 */
const MOST_MS = 1000;
/** Like the library: line by line, or in pieces when it can go over the end of a line. */
const OVER_LINES = /\\[sWDnr]|\n|\r|\[\^/;
const PIECE = 10_000;
const WORK = `onmessage = ({ data: { text, source, flags, piece } }) => {
  const wanted = new RegExp(source, flags);
  const go = (part) => { wanted.lastIndex = 0; for (let found = wanted.exec(part); found; found = wanted.exec(part)) if (!found[0]) wanted.lastIndex += 1; };
  if (piece) for (let at = 0; at < text.length; at += piece) go(text.slice(at, at + piece)); else text.split('\\n').forEach(go);
  postMessage(true);
};`;

/** One that has answered waits for the next text: a new one takes so long that the marks would blink at every letter. */
let spare: Worker | null = null;
let address = '';

/**
 * `done(false)`: it did not come to an end in time. Where it cannot be tried it passes. Returns what gives the try up: then nothing is said.
 */
export function endsIn(text: string, { search, caseSensitive }: SearchQuery, done: (good: boolean) => void): () => void {
  let worker = spare;
  spare = null;
  let over = false;
  let timer = 0;
  const end = (good: boolean | null, keep = false) => {
    if (over) return;
    over = true;
    clearTimeout(timer);
    if (keep && !spare) spare = worker;
    else worker?.terminate();
    if (good !== null) done(good);
  };
  try {
    worker ??= new Worker((address ||= URL.createObjectURL(new Blob([WORK], { type: 'text/javascript' }))));
    timer = window.setTimeout(() => end(false), MOST_MS);
    worker.onmessage = () => end(true, true);
    worker.onerror = () => end(true);
    worker.postMessage({ text, source: search, flags: caseSensitive ? 'gmu' : 'gmui', piece: OVER_LINES.test(search) ? PIECE : 0 });
  } catch { queueMicrotask(() => end(true)); }                // not at once: whoever asks is in the middle of a change
  return () => end(null);
}
