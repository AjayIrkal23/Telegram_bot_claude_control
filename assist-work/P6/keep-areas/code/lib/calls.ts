import { VpcError } from '../../../core/index.ts';
import type { Calls } from '../types/code.ts';

type Act = (id: string, args?: object, opts?: { quiet?: boolean }) => Promise<any>;
const QUIET = { quiet: true };
/** What `rfiles.read` gives at once, and `rfiles.write` takes. */
export const ROOT_LIMIT = 262_144;

/** The same two calls for his own files and for those of root, which vpc-root reads and writes (contracts 10.3). */
export function callsOf(act: Act): Calls {
  return {
    open: async (path, root) => {
      if (!root) return act('code.open', { path }, QUIET);
      const [piece, facts] = await Promise.all([act('rfiles.read', { path, offset: 0, limit: ROOT_LIMIT, tail: false }, QUIET), act('rfiles.stat', { path }, QUIET)]);
      if (piece.binary) throw new VpcError('refused', 'That is not text.', { reason: 'binary' });
      if (!piece.sha256) throw new VpcError('refused', 'The editor takes up to 256 KB as root.', { reason: 'large', size: piece.size });
      return { path, text: piece.text, size: piece.size, mtime: facts.mtime ?? 0, sha256: piece.sha256, can_write: true, secret: true, project: null };
    },
    save: async (path, text, sha256, root) => {
      if (!root) return act('code.save', { path, text, sha256 }, QUIET);
      const { sha256: now } = await act('rfiles.write', { path, text, sha256 }, QUIET);
      return { sha256: now, secret: true };
    },
  };
}
