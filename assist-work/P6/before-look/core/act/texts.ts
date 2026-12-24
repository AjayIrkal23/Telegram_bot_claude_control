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
  return filled.charAt(0).toUpperCase() + filled.slice(1);
}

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

type Caps = Record<string, boolean | string | string[]>;
const has = (caps: Caps, name: string) => (Array.isArray(caps[name]) ? (caps[name] as string[]).length > 0 : Boolean(caps[name]));

/** Why this PC cannot do something that needs these `caps`, or null when it can. */
export function absent(needs: string[] | undefined, caps: Caps, pc: Pc): string | null {
  const missing = needs?.find((name) => !has(caps, name));
  return missing ? put(ABSENT[missing] ?? '{pc} does not have this.', { pc: pc.name }) : null;
}
