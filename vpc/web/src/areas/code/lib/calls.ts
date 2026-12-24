import { VpcError } from '../../../core/index.ts';
import type { Calls } from '../types/code.ts';
import { asError } from '../work/error.ts';

type Act = (id: string, args?: object, opts?: { quiet?: boolean }) => Promise<any>;
const QUIET = { quiet: true };
/** What `rfiles.read` gives at once, and `rfiles.write` takes. */
export const ROOT_LIMIT = 262_144;

/** The same two calls for his own files and for those of root, which vpc-root reads and writes (contracts 10.3). `unlock` asks him: true when the PC is unlocked afterwards. */
export function callsOf(act: Act, unlock: () => Promise<boolean>): Calls {
  /** The lock came in the middle of his work: he unlocks, and the saving goes on. */
  const saving = async (id: string, args: object) => {
    try { return await act(id, args, QUIET); } catch (failed) {
      if (asError(failed).code !== 'locked' || !await unlock()) throw failed;
      return act(id, args, QUIET);
    }
  };
  return {
    open: async (path, root) => {
      if (!root) return act('code.open', { path }, QUIET);
      const [piece, facts] = await Promise.all([act('rfiles.read', { path, offset: 0, limit: ROOT_LIMIT, tail: false }, QUIET), act('rfiles.stat', { path }, QUIET)]);
      if (piece.binary) throw new VpcError('refused', 'That is not text.', { reason: 'binary' });
      if (!piece.sha256) throw new VpcError('refused', 'The editor takes up to 256 KB as root.', { reason: 'large', size: piece.size });
      return { path, text: piece.text, size: piece.size, mtime: facts.mtime ?? 0, sha256: piece.sha256, can_write: true, secret: true, project: null };
    },
    save: async (path, text, sha256, root) => {
      if (!root) return saving('code.save', { path, text, sha256 });
      const { sha256: now } = await saving('rfiles.write', { path, text, sha256 });
      return { sha256: now, secret: true };
    },
  };
}
