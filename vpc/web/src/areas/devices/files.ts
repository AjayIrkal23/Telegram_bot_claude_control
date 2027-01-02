/** Paths of the picker: a name that is no UTF-8 goes back to the PC as its bytes (contracts 10.3, files). */
import { b64u, concat, unb64u, utf8 } from '../../core/lib/bytes.ts';
import type { SystemWords } from '../../core/index.ts';
import type { FileEntry, Ref } from './types.ts';

const bytesOf = ({ path, b }: Ref): Uint8Array => (b ? unb64u(b) : utf8(path));

/** What lies in a folder under that name. */
export function within(folder: Ref, entry: FileEntry, paths: SystemWords['path']): Ref {
  const path = paths.join(folder.path, entry.name);
  if (!folder.b && !entry.b) return { path };
  const [start, name] = [bytesOf(folder), entry.b ? unb64u(entry.b) : utf8(entry.name)];
  return { path, b: b64u(concat(start, start.at(-1) === 47 ? new Uint8Array() : utf8('/'), name)) };
}

/** The argument `path` of an action: `path`, or `path_b` when only its bytes say which one. */
export const pathArg = ({ path, b }: Ref): { path: string } | { path_b: string } => (b ? { path_b: b } : { path });
