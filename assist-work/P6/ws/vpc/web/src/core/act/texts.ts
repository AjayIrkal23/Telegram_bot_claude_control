import type { Pc } from '../types/pc.ts';
import type { ActionMeta } from '../types/registry.ts';

const SHOWN = 6;

function word(value: unknown): string {
  if (typeof value === 'boolean') return value ? 'on' : 'off';
  if (Array.isArray(value)) {
    const more = value.length - SHOWN;
    return value.slice(0, SHOWN).map(String).join(', ') + (more > 0 ? ` and ${more} more` : '');
  }
  return value === null || value === undefined ? '' : String(value);
}

const put = (text: string, values: Record<string, unknown>): string =>
  text.replace(/\{(\w+)\}/g, (_, name: string) => word(values[name])).trim();

/** A text of the registry with its places filled: first what the page gives, then the arguments, then the PC's name. */
export function fill(text: string, pc: Pc, args: Record<string, unknown> = {}, vars: Record<string, string> = {}): string {
  const filled = put(text, { pc: pc.name, ...args, ...vars });
  if (filled.startsWith(pc.name)) return filled;                 // a name stays as it is written
  return filled.charAt(0).toUpperCase() + filled.slice(1);
}

/** `title` is the question, `does` the same as a statement for the button, `text` what else there is to say, `lines` what it costs. */
export type Question = { title: string; does: string; text: string; lines?: { name: string; note: string }[] };

/**
 * The question of an action, out of its `before`: the sentence that ends in "?", and the rest. Question and button name the PC, also where the
 * registry forgets it: nobody shall restart the wrong one. On a PC that others use it says so.
 */
export function questionFor(meta: ActionMeta, pc: Pc, args: Record<string, unknown> = {}, vars: Record<string, string> = {}): Question {
  const before = meta.before.includes('?') ? meta.before : `${meta.title}? ${meta.before}`;
  const end = before.indexOf('?');
  const start = before.lastIndexOf('. ', end) + 1;
  const asked = before.slice(start, end).trim();
  const named = asked.includes('{pc}') || asked.includes(pc.name) || meta.id === 'power.wake';          // that one is about the PC in {name}
  const head = named ? asked : `${asked} on {pc}`;
  const rest = fill(`${before.slice(0, start)} ${before.slice(end + 1)}`, pc, args, vars);
  const others = pc.shared && !/colleague|other people|everybody|somebody used/i.test(rest) ? `Colleagues work on ${pc.name}.` : '';
  const does = fill(head, pc, args, vars);
  return { title: `${does}?`, does, text: [others, rest].filter(Boolean).join(' ') };
}

/** "Hold to restart girni". What does not begin with a verb is said after a colon. */
export const holdText = (does: string): string => (/^[A-Z][a-z]+ /.test(does) ? `Hold to ${does.charAt(0).toLowerCase()}${does.slice(1)}` : `Hold: ${does}`);

/** Whether this call asks first, and how (contracts 10.1, `ask` and `ask_if`). */
export function askFor(meta: ActionMeta, pc: Pc, args: Record<string, unknown>): '' | 'tap' | 'hold' {
  if (meta.level === 'D') return 'hold';
  const given: Record<string, unknown> = { ...args, pc: pc.name, shared: pc.shared };
  const holds = Object.entries(meta.ask_if).every(([name, wanted]) =>
    (Array.isArray(wanted) ? wanted.includes(given[name]) : wanted === given[name]));
  return holds ? meta.ask : '';
}

const ABSENT: Record<string, string> = {
  wifi: '{pc} has no Wi-Fi card.',
  bluetooth: '{pc} has no Bluetooth adapter.',
  camera: '{pc} has no camera.',
  sound_out: '{pc} has no sound output.',
  desktop: 'Nobody is logged in at {pc}, so there is no desktop.',
  docker: 'Docker does not run on {pc}.',
  pm2: 'pm2 does not run on {pc}.',
  claude: '{pc} has no bot, and Claude is started through it.',
  warp: '{pc} has no WARP.',
  face_guard: '{pc} has no Face Guard.',
  extension: 'This comes after the next log-out at {pc}.',
  mutter: '{pc} runs another kind of desktop.',
  x11: '{pc} runs another kind of desktop.',
  own: 'Not on {pc}: other people work there.',
  wake: '{pc} cannot switch on another PC.',
  rtc: '{pc} has no direct way for the picture.',
};

/** The same in the few words that stand at the right end of a row. */
const BRIEF: Record<string, string> = {
  wifi: 'No Wi-Fi card', bluetooth: 'No adapter', camera: 'No camera', sound_out: 'No sound output', desktop: 'Nobody is logged in', docker: 'Docker does not run',
  pm2: 'pm2 does not run', claude: 'No bot there', warp: 'No WARP', face_guard: 'No Face Guard', extension: 'After the next log-out', mutter: 'Another desktop',
  x11: 'Another desktop', own: 'Other people work there', wake: 'Cannot wake another', rtc: 'No direct way',
};

type Caps = Record<string, boolean | string | string[]>;
const has = (caps: Caps, name: string) => (Array.isArray(caps[name]) ? (caps[name] as string[]).length > 0 : Boolean(caps[name]));

/** Why this PC cannot do something that needs these `caps`, or null when it can. */
export function absent(needs: string[] | undefined, caps: Caps, pc: Pc, brief = false): string | null {
  const missing = needs?.find((name) => !has(caps, name));
  if (!missing) return null;
  return brief ? BRIEF[missing] ?? 'Not there' : put(ABSENT[missing] ?? '{pc} does not have this.', { pc: pc.name });
}
