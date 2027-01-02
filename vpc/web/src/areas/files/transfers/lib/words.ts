import { formatBytes, formatDuration, formatRate } from '../../../../core/index.ts';
import { homeOf } from '../../hooks/usePlaces.ts';
import { isVisible, pathsOf } from './core.ts';
import type { Item, Row } from '../types.ts';

export const files = (n: number): string => `${n} ${n === 1 ? 'file' : 'files'}`;
/** Never more than the whole: a PC may count what it sends twice. */
export const sizes = (done: number, size: number): string => `${formatBytes(Math.min(done, size))} of ${formatBytes(size)}`;
export const percent = (part: number): string => `${Math.floor(Math.min(part, 1) * 100)} %`;

/** Why something did not come through, in one sentence, by the code of the PC. `pc` keeps the list, `peer` is the other one of a copy. */
export function why(code: string | undefined, pc: string, peer = 'The other PC'): string {
  switch (code) {
    case 'cut': return 'The line broke.';
    case 'full': return 'The disk is full.';
    case 'exists': return 'There is something with that name.';
    case 'gone': return 'It is not there any more.';
    case 'changed': return 'It changed while it was copied.';
    case 'permission': return 'No permission.';
    case 'link': return 'It is a link.';
    case 'sum': return 'It arrived damaged and was thrown away.';
    case 'away': return `${peer} did not answer for 10 minutes.`;
    case 'off_list': return `${peer} is off the list.`;
    case 'stopped': return `${peer} ended it: it was locked or stopped there.`;
    case 'certificate': return `${peer} could not prove that it is ${peer}. Nothing was sent.`;
    case 'address': return `The way to ${peer} leads somewhere else. Nothing was sent.`;
    case 'unknown': return `${pc} has no note of it any more. Look into the folder.`;
    default: return 'It did not come through.';
  }
}

/** What stands below the name of a file that goes into a PC. */
export function says({ state, sent, size, error, pc, checked }: Item, rate: number): string {
  const part = percent(size ? sent / size : 1);
  switch (state) {
    case 'waits': return sent ? `Waits at ${part}` : 'Waits';
    case 'runs': return [sizes(sent, size), rate ? formatRate(rate) : ''].filter(Boolean).join(', ');
    case 'checks': return 'All of it is there. Comparing it.';
    case 'again': return isVisible() ? `Waits for the line at ${part}` : `Waits for the app at ${part}`;
    case 'locked': return `Waits at ${part} until ${pc} is unlocked`;
    case 'paused': return `Paused at ${part}`;
    case 'taken': return 'There is something with that name';
    case 'done': return checked === false ? `${formatBytes(size)}, saved, but it could not be compared` : formatBytes(size);
    case 'failed': return error;
    case 'stopped': return 'Stopped';
  }
}

/** `Downloads`. The home folder mostly has the name of the PC or of its user, which says nothing beside the name of the PC. */
export const placeName = (pc: string, path: string): string => (path === homeOf(pc) ? 'Home' : pathsOf(pc).name(path));

/** Minutes are enough: a number that jumps each second helps nobody. */
export function timeLeft(bytes: number, rate: number): string {
  if (!rate || bytes <= 0) return '';
  const seconds = bytes / rate;
  return seconds < 10 ? 'a few seconds left' : seconds < 60 ? 'under a minute left' : `${formatDuration(Math.ceil(seconds / 60) * 60)} left`;
}

/** After "Skip" for all of them. */
export const nothingCopied = (n: number, name: string, to: string): string =>
  `Nothing copied: ${n === 1 ? `${name} is` : n === 2 ? 'both files are' : `all ${n} files are`} on ${to} already.`;

/** `Gate_5`, `film.mp4`, or `film.mp4 and 3 more` */
export const nameOf = ({ name, files: n = 1 }: Pick<Row, 'name' | 'files'>): string => (n > 1 ? `${name} and ${n - 1} more` : name);
