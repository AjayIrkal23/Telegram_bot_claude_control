import type { SystemWords } from '../../../core/index.ts';
import type { Command, Folders } from '../types/term.ts';

/** Saved commands: for every folder (`term.cmd.all`) and for one project. They lie on their own PC as plain text (contracts 10.3, `vpc.prefs.set`). */
export const EVERYWHERE = 'term.cmd.all';
const MOST = 40;
const LONGEST = 4000;                   // characters of one folder, as the PC takes them
const LAST = 20;

export async function placeFor(folder: string): Promise<string> {
  const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(folder)));
  return `term.cmd.${Array.from(hash.slice(0, 5), (byte) => byte.toString(16).padStart(2, '0')).join('')}`;
}

/** The project in which the terminal stands: its folder, however deep he is in it. Outside of all projects the folder itself. */
export function projectOf(folder: string, { projects }: Folders, paths: SystemWords['path']): string {
  const known = new Set(projects.map(({ path }) => path));
  return paths.parts(folder).map(({ path }) => path).findLast((path) => known.has(path)) ?? folder;
}

export function readCommands(kept: unknown): Command[] {
  return Array.isArray(kept) ? kept.filter((one): one is Command => typeof one?.name === 'string' && typeof one?.text === 'string' && one.text !== '').slice(0, MOST) : [];
}

/** The new list, or why it cannot be saved. */
export function withCommand(list: Command[], one: Command, before?: Command): Command[] | string {
  const text = one.text.trim();
  if (!text) return 'Write the command.';
  const name = one.name.trim() || text.split('\n')[0].slice(0, 40);
  const next = before ? list.map((other) => (other === before ? { name, text } : other)) : [...list, { name, text }];
  if (next.length > MOST) return `There are ${MOST} commands here already. Delete one first.`;
  return JSON.stringify(next).length > LONGEST ? 'Together the commands of one folder may have 4,000 characters. This one is too long.' : next;
}

/**
 * Whether the program asks for a password: what he answers must not stand among the commands that he typed last. On a phone the question breaks over several
 * rows, and that of git holds an address with a colon of its own.
 */
const SECRET = /(password|passwort|passphrase|passcode|\bpin\b|token|otp|verification code).*[:?]$/i;
export const asksSecret = (screen: string): boolean => SECRET.test(screen.trimEnd().split('\n').slice(-3).join(''));

/** The last ones that he typed in line mode. They are nowhere but here, and gone with the page. */
const typed = new Map<string, string[]>();
export const lastTyped = (pc: string): string[] => typed.get(pc) ?? [];
export function remember(pc: string, text: string): void {
  if (text.trim()) typed.set(pc, [text, ...lastTyped(pc).filter((one) => one !== text)].slice(0, LAST));
}
export const forgetTyped = (): void => typed.clear();
