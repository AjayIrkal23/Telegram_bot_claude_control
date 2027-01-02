import type { Go } from './goes.ts';
import { files, timeLeft } from './words.ts';

export type Summary = { title: string; note: string; left: string; part: number; state: Go['state'] };

const ORDER: Go['state'][] = ['asks', 'full', 'moves', 'waits', 'paused', 'failed'];
const sum = (list: number[]): number => list.reduce((all, one) => all + one, 0);

/** Everything in one line and one bar, for the strip: "2 of 4 files on girni". What asks him something comes first. `null`: there is nothing to say. */
export function summarize(goes: Go[], rate: (sent: number) => number): Summary | null {
  const open = goes.filter(({ state }) => state !== 'done');
  const state = ORDER.find((one) => open.some((go) => go.state === one));
  if (!state) return null;
  const shown = open.filter((go) => go.state !== 'failed');
  const [of, over, size, sent] = [sum(shown.map((go) => go.of)), sum(shown.map((go) => go.over)), sum(shown.map((go) => go.size)), sum(shown.map((go) => go.sent))];
  const first = open.find((go) => go.state === state)!;
  const targets = new Set(shown.map(({ to }) => to));
  const part = size ? Math.min(1, sent / size) : 0;
  if (state === 'failed') {
    const failed = sum(open.map((go) => go.failed));
    // Of a single one the reason stands before its name, when it is one sentence.
    const reason = failed === 1 && first.name ? first.note.match(/^([^.]+)\.?$/)?.[1] : undefined;
    return { title: failed ? `${files(failed)} did not come through` : 'Folders were not made', note: reason ? `${reason}: ${first.name}` : first.note, left: '', part: 0, state };
  }
  if (state === 'asks') return { title: 'A name is taken', note: `${first.name}${first.to ? ` on ${first.to}` : ''}. What should happen?`, left: '', part, state };
  if (state === 'full') { const [title, ...rest] = first.note.split(': '); return { title, note: rest.join(': '), left: '', part, state }; }
  const title = of > 1 ? `${over} of ${files(of)}${targets.size === 1 && first.to ? ` on ${first.to}` : ''}` : first.name || 'Getting ready';
  // A long name is cut at its end. What holds it up stands before it, so that it is never what is cut.
  const note = first.lock ?? (of > 1 && first.name && first.note !== first.name ? (state === 'moves' ? [first.name, first.note] : [first.note, first.name]).join(', ') : first.note);
  return { title, note, left: state === 'moves' ? timeLeft(size - sent, rate(sent)) : '', part, state };
}
