import { VpcError } from '../../../core/net/error.ts';
import type { Entry } from '../types/files.ts';

const now = 1_766_460_000;
export const entry = (name: string, more: Partial<Entry> = {}): Entry =>
  ({ name, type: name.includes('.') ? 'file' : 'dir', size: name.includes('.') ? 2_202_010 : 4096, mtime: now - name.length * 3600, mode: name.includes('.') ? '0644' : '0755', owner: 'mercy', ...more });

export const PLACES = [
  { id: 'home', name: 'Home', path: '/home/mercy' }, { id: 'projects', name: 'CODE_FILES', path: '/home/mercy/CODE_FILES' }, { id: 'downloads', name: 'Downloads', path: '/home/mercy/Downloads' },
  { id: 'trash', name: 'Trash' }, { id: 'drives', name: 'Drives' }, { id: 'root', name: '/', path: '/' },
];

type Folders = Record<string, Entry[] | (() => Entry[])>;

/** Answers like the PC, for the tests and for the scenes: `folders` is what lies where, `more` stands over it. Each list has 200 a page, folders first. */
export function diskOf(folders: Folders, more: Record<string, unknown> = {}) {
  const asked: { id: string; args: any }[] = [];
  const answer = (id: string, args: any): unknown => {
    asked.push({ id, args });
    if (id in more) { const given = more[id]; return typeof given === 'function' ? given(args) : given; }
    const [service, verb] = id.split('.');
    if (id === 'files.places') return { rows: PLACES };
    if (service !== 'files' && service !== 'rfiles') return undefined;
    const path: string = args.path_b ? `?${args.path_b}` : args.path;
    if (verb === 'list') {
      const found = folders[path];
      if (!found) throw new VpcError('not_found', 'It is not there any more.', { reason: 'gone' });
      const all = (typeof found === 'function' ? found() : found).filter(({ name, kept }) => args.hidden || kept || !name.startsWith('.'));     // as the PC does
      const key = (one: Entry) => (args.sort === 'name' ? one.name.toLowerCase() : one[args.sort as 'size' | 'mtime']);
      const sorted = [...all].sort((a, b) => Number(b.type === 'dir') - Number(a.type === 'dir') || (key(a) < key(b) ? -1 : 1) * (args.desc ? -1 : 1));
      return { path: args.path_b ? '/home/mercy/caf\ufffd' : path, ...(args.path_b ? { path_b: args.path_b } : {}), parent: path === '/' ? null : path.replace(/\/[^/]*$/, '') || '/',
        entries: sorted.slice(args.page * 200, (args.page + 1) * 200), total: all.length, page_size: 200 };
    }
    if (verb === 'stat') {
      const name = String(path).split('/').at(-1)!;
      const mime = /\.(png|jpe?g)$/.test(name) ? 'image/png' : /\.pdf$/.test(name) ? 'application/pdf' : name.includes('.') ? 'text/plain' : 'inode/directory';
      return { ...entry(name), path, group: 'mercy', mime, can_read: true, can_write: service === 'rfiles' || path.startsWith('/home') };
    }
    return undefined;
  };
  return { answer, asked, of: (id: string) => asked.filter((one) => one.id === id).map(({ args }) => args) };
}

export const HOME = [
  entry('CODE_FILES'), entry('Downloads'), entry('photos'), entry('.config'), entry('report.pdf'), entry('notes.txt', { size: 812 }), entry('film.mp4', { size: 1_534_000_000 }),
  entry('backup', { type: 'link', target: '/mnt/backup' }), entry('caf\ufffd', { b: 'Y2Fm6Q' }),
];
