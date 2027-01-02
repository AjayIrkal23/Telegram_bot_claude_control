import type { SystemWords } from '../../../core/index.ts';
import { b64u, concat, unb64u, utf8 } from '../../../core/lib/bytes.ts';
import type { Entry, Item, Listing, Ref } from '../types/files.ts';

type Paths = SystemWords['path'];

/** A name that is no UTF-8 is shown with a sign in place of what nobody can read, and goes back to the PC as its bytes. */
const bytesOf = ({ path, b }: Ref): Uint8Array => (b ? unb64u(b) : utf8(path));

export const refOf = (path: string, b?: string | null): Ref => (b ? { path, b } : { path });

/** What lies in a folder under that name. */
export function within(folder: Ref, entry: { name: string; b?: string }, paths: Paths): Ref {
  const path = paths.join(folder.path, entry.name);
  if (!folder.b && !entry.b) return { path };
  const [start, name] = [bytesOf(folder), entry.b ? unb64u(entry.b) : utf8(entry.name)];
  return { path, b: b64u(concat(start, start.at(-1) === 47 ? new Uint8Array() : utf8('/'), name)) };
}

export const itemsOf = (listing: Listing, paths: Paths): Item[] =>
  listing.entries.map((entry: Entry) => ({ ...entry, ref: within(refOf(listing.path, listing.path_b), entry, paths) }));

/** An argument that is one path: `path`, or `path_b` when only its bytes say which one. */
export const one = (name: string, { path, b }: Ref): Record<string, string> => (b ? { [`${name}_b`]: b } : { [name]: path });

/** An argument that is a list of them. */
export function many(refs: Ref[]): { items?: string[]; items_b?: string[] } {
  const [plain, raw] = [refs.filter(({ b }) => !b), refs.filter(({ b }) => b)];
  return { ...(plain.length || !raw.length ? { items: plain.map(({ path }) => path) } : {}), ...(raw.length ? { items_b: raw.map(({ b }) => b!) } : {}) };
}

export const same = (a: Ref, b: Ref): boolean => a.path === b.path && a.b === b.b;
export const keyOf = ({ path, b }: Ref): string => b ?? path;

/** The page of a folder: `[pc, 'files', 'at' | 'root', path, bytes?]`. */
export const pathTo = (pc: string, ref: Ref, root: boolean): string[] => [pc, 'files', root ? 'root' : 'at', ref.path, ...(ref.b ? [ref.b] : [])];

const SLASH = 47;
/** Every folder on the way to it, the disk first, each with its bytes where the text cannot say them. */
export function wayTo(ref: Ref, paths: Paths): { name: string; ref: Ref }[] {
  const parts = paths.parts(ref.path);
  if (!ref.b) return parts.map(({ name, path }) => ({ name, ref: { path } }));
  const bytes = bytesOf(ref);
  const ends = [...bytes].flatMap((byte, i) => (byte === SLASH && i ? [i] : []));
  return parts.map(({ name, path }, i) => ({ name, ref: i === 0 ? { path } : { path, b: b64u(bytes.slice(0, ends[i - 1] ?? bytes.length)) } }));
}

/** What he is shown in place of the name of a file that a save left beside another one. */
export const nameOf = ({ name, kept }: Pick<Item, 'name' | 'kept'>): string => kept?.title ?? name;

/** "report.pdf" or "12 items", for the questions of the registry. */
export const countOf = (items: Pick<Item, 'name' | 'kept'>[]): string => (items.length === 1 ? nameOf(items[0]) : `${items.length} items`);

/** For the head of a sheet that asks something about it, and for a notice: a long name would fill a phone. Its beginning and its ending; its own sheet has the whole of it. */
export function brief(name: string): string {
  const signs = [...name];                               // an emoji is two units of a text: cut between them it would be two boxes
  return signs.length > 56 ? `${signs.slice(0, 36).join('')}…${signs.slice(-16).join('')}` : name;
}

/** "name (2).ext", for something whose name is taken. */
export function second(name: string, number: number): string {
  const dot = name.lastIndexOf('.');
  const [stem, ending] = dot > 0 ? [name.slice(0, dot), name.slice(dot)] : [name, ''];
  return `${stem.replace(/ \(\d+\)$/, '')} (${number})${ending}`;
}
