import { go, usePc, useSession, useSystem } from '../../../core/index.ts';
import { copyText } from '../../terminal/lib/copy.ts';
import { useNewTerminal } from '../../terminal/list/NewSheet.tsx';
import { one, wayTo } from '../lib/refs.ts';
import type { Ref } from '../types/files.ts';

/** What a shell needs of a folder or a file: one that is open in it (for a file: in the folder where it lies), and its path. Null where there is none. */
export function useHere(ref: Ref, isFolder: boolean, root: boolean, onClose: () => void) {
  const pc = usePc();
  const { terminal, path } = useSystem();
  const { actions } = useSession();
  const make = useNewTerminal();
  const folder = isFolder ? ref : wayTo(ref, path).at(-2)?.ref ?? ref;
  return {
    word: `${terminal} here`,
    // The sheet stays until it is there: as root he may still say no.
    open: actions.has(root ? 'term.root.new' : 'term.new') ? async () => { const id = await make(one('folder', folder), root); onClose(); go([pc.name, 'terminal', id]); } : null,
    // A name that is no text is shown with a sign for what nobody can read: copied, it would lead nowhere.
    copy: ref.b ? null : () => { onClose(); return copyText(ref.path, 'Copied the path.'); },
  };
}
