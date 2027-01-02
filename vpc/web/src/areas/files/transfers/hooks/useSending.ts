import { useCallback, useEffect } from 'react';
import { toast, usePc } from '../../../../core/index.ts';
import { keyOf } from '../../lib/refs.ts';
import type { Ref } from '../../types/files.ts';
import { send } from '../queue/control.ts';
import { onCopied } from '../queue/copy.ts';
import { onMade, onOver, queue } from '../queue/store.ts';
import type { Picked } from '../types.ts';
import { files } from '../lib/words.ts';

/** Sends into the folder on view, or into one of its list, and reads it again when something has arrived in it. */
export function useSending(here: Ref, root: boolean, again: () => Promise<void>): (picked: Picked, into?: Ref) => void {
  const { name } = usePc();
  const key = keyOf(here);
  useEffect(() => {
    let timer = 0;
    // A hundred small files in a second are one look at the folder.
    const soon = () => { if (!timer) timer = window.setTimeout(() => { timer = 0; void again(); }, 400); };
    const inView = (pc: string, dir: Ref) => pc === name && keyOf(dir).startsWith(key);
    const ends = [
      onOver(({ pc, dir, state }) => { if (state === 'done' && inView(pc, dir)) soon(); }),
      onMade((pc, dir) => { if (inView(pc, dir)) soon(); }),
      onCopied(({ to }) => { if (to === name) soon(); }),
    ];
    return () => { clearTimeout(timer); ends.forEach((end) => end()); };
  }, [name, key, again]);
  return useCallback((picked, into) => {
    if (!picked.files.length && !picked.folders.length) { if (picked.left.length) toast(`${files(picked.left.length)} cannot be read here.`, 'warn', name); return; }
    const id = send(picked, { pc: name, dir: into ?? here, root });
    if (picked.files.length && !queue.get().items.some(({ batch }) => batch === id)) toast(`${files(picked.files.length)} on the way already.`, 'info', name);
  }, [name, key, root]);
}
