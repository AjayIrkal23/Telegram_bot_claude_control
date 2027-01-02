/** Sentences that stand in more than one place of this area. */
export const forEverybody = (pc: string): string => `Everybody who works on ${pc} with this login uses these accounts.`;

export const claudeText = (who: string | null): string => who ?? 'nobody';
export const githubText = (who: string | null): string => (who === null ? 'did not answer' : who || 'nobody');

export const ONE_AT_A_TIME = 'One session at a time in a folder. Stop it first to resume another chat.';
export const STOPPING = 'Stopping… it can take a minute.';
/** The PC's `gone`: replaced, or ended by itself (its time limit, a restart of the PC). Nothing tells which. The chat's words. */
export const LOGIN_OVER = 'This login is over: it has ended, or a newer one took its place.';

export const HOME = 'Home folder';
/** The last part of a project's name; those of a second root are called `<root>/<name>`. */
export const labelOf = (name: string): string => name.split('/').at(-1) || HOME;

export const sessions = (n: number): string => `${n} session${n === 1 ? '' : 's'}`;
export const folders = (n: number): string => `${n} folder${n === 1 ? '' : 's'}`;
