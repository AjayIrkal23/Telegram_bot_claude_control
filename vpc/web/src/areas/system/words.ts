/** What only Ubuntu names so. A Windows PC brings its own words here (contracts 24); nothing else in this area holds them. */
export const WORDS = {
  programs: 'Programs (apt)',
  kinds: [{ v: 'apt', label: 'apt' }, { v: 'snap', label: 'Snap' }] as { v: 'apt' | 'snap'; label: string }[],
  snaps: 'Snaps',
};

/** What a restart does, in its question: the reason that a PC gives for a container is about its end. */
export const RUNS_AGAIN = 'It stands still for a moment and runs again.';

/** The warning above an upgrade on a PC that others work on: what of it replaces software under running work. */
export function heavyWarning(names: string[]): string | null {
  const hit = (pattern: RegExp) => names.some((name) => pattern.test(name));
  const parts = [
    hit(/^(lib)?nvidia|^nvidia/) && 'the NVIDIA driver stack',
    hit(/^mariadb/) && 'MariaDB',
    hit(/^postgresql/) && 'PostgreSQL',
    hit(/^linux-(image|modules|headers)/) && 'the kernel',
  ].filter(Boolean) as string[];
  if (!parts.length) return null;
  const list = parts.length === 1 ? parts[0] : `${parts.slice(0, -1).join(', ')} and ${parts.at(-1)}`;
  return `This replaces ${list} under running work.`;
}
