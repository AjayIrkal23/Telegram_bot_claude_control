// What is wrong with one press and what of the list no run has reached: pure functions, so that they are tested alone.
import { isDeepStrictEqual } from 'node:util';
import { HOLDS_BACK } from '../kinds.mjs';

const COMPLETES = new Set(['click', 'tap', 'enter', 'space', 'hold']);

/** `*` as the value of one argument takes anything that is there: for what is new in every run (the id of a device paired a
 * second ago). The PC, the id and the names of the arguments are compared as ever. */
const matches = (want, got) => isDeepStrictEqual(want, got) || Boolean(want?.args && got.args && want.pc === got.pc && want.id === got.id
  && isDeepStrictEqual(Object.keys(want.args).sort(), Object.keys(got.args).sort())
  && Object.entries(want.args).every(([name, value]) => value === '*' || isDeepStrictEqual(value, got.args[name])));

/** `seen`: what the press did; `expect`: place -> [{pc, id, args}] of qa/expect/<area>.json. A `null` among them: one piece of code
 * serves several rows, and some of them send nothing of their own. */
export function faultsOf(press, expect = {}) {
  const faults = [];
  const { how, sent, ran, changed, off, kind, console: said = [], opened } = press;
  const allowed = expect[press.place] ?? [];
  if (HOLDS_BACK.has(how)) {
    if (sent.length) faults.push(`sends although he let go early: ${JSON.stringify(sent)}`);
  } else {
    for (const one of sent.filter((s) => !allowed.some((e) => matches(e, s)))) faults.push(`sends what qa/expect does not name: ${JSON.stringify(one)}`);
    if (!sent.length && !opened && COMPLETES.has(how) && allowed.length && !allowed.includes(null)) faults.push('does not send what qa/expect names');
  }
  const dead = !off && !sent.length && !changed && !HOLDS_BACK.has(how);
  if (dead) faults.push(ran.length ? 'dead: the function ran, he sees nothing and nothing is sent' : 'dead: nothing runs');
  else if (!off && !ran.length && !['link', 'summary', 'field', 'choose', 'switch', 'slider', 'scroll'].includes(kind) && !HOLDS_BACK.has(how)) faults.push('no function of the app ran');
  faults.push(...said.map((line) => `console: ${line}`));
  return { dead, faults: [...faults, ...(press.faults ?? [])] };
}

/** Why a scene or a step failed, in one line. A browser that is gone is no fault of the page: the error ends the run. */
export function why(error) {
  const text = String(error.message);
  if (text.includes('has been closed')) throw error;
  return text.split('\n')[0];
}

/** The page id of a route: `['mercy','settings','wifi']` is the page `wifi`, `[]` is home. */
export const pageOf = (route) => route.replace(/^settings\//, '') || 'home';

/** Whether a sent action answers the question of a line: `question:id` or `question:id(key=a|b)`. */
export function asked(place, one) {
  const [, id, key, value] = /^question:([^(]+)(?:\((\w+)=([^)]*)\))?$/.exec(place) ?? [];
  return one.id === id && (!key || key === 'shared' || value.split('|').includes(String(one.args?.[key])));
}

/**
 * The places of the list that nothing reached. `done`: {ran: Set of places a press ran, ever: Set of places that ran at all,
 * seen: Set of "file:line:col" drawn, pages, states: Set, sent: [{id, args, asked, changes}]}. What can come back is asked of
 * an area only when something of it changes a PC.
 */
export function missingOf(items, done) {
  const drawn = [...done.seen].map((made) => { const [file, line] = made.split(':'); return { file, line: Number(line) }; });
  const reached = (item) => {
    if (item.kind === 'control') return item.type && item.type !== 'jsx' && item.type !== 'link' ? done.ever.has(item.place) : done.ran.has(item.place);
    if (item.kind === 'component') return drawn.some((one) => one.file === item.file && one.line >= item.from && one.line <= item.to);
    if (item.kind === 'page') return done.pages.has(item.place.slice(5));
    if (item.kind === 'state') return done.states.has(item.place);
    if (item.kind === 'answer') return done.answers?.has(item.place) || done.states.has(item.place) || !done.sent.some((one) => one.changes !== false);
    return done.sent.some((one) => one.asked && asked(item.place, one));
  };
  return items.filter((item) => !reached(item)).map((item) => item.place);
}

/** At most 3 places in 100 may be exempt, each with a reason. */
export function exemptFaults(items, exempt) {
  const known = new Set(items.map((item) => item.place));
  const count = Object.keys(exempt).filter((place) => known.has(place)).length;
  const faults = [
    ...Object.entries(exempt).filter(([, why]) => !String(why).trim()).map(([place]) => `exempt without a reason: ${place}`),
    ...Object.keys(exempt).filter((place) => !known.has(place)).map((place) => `exempt, but not in the list: ${place}`),
    ...(count * 100 > items.length * 3 ? [`${count} of ${items.length} places are exempt, more than 3 in 100`] : []),
  ];
  return { count, faults };
}
