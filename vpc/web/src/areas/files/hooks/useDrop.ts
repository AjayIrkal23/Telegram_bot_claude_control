import { useEffect, useRef, useState, type DragEvent } from 'react';
import { pickedDrop, pickedFiles } from '../transfers/lib/tree.ts';
import type { Picked } from '../transfers/types.ts';

const hasFiles = ({ dataTransfer }: DragEvent): boolean => dataTransfer.types.includes('Files');
/** The folder in the list that lies under the pointer: `EntryRow` marks each with its key. */
const under = ({ target }: DragEvent): string | null => (target as Element).closest?.('[data-dir]')?.getAttribute('data-dir') ?? null;

/**
 * Files and folders that are let go over the page, and files that are pasted while this folder has the page (`paste`). `onPicked` is null where nothing can be
 * put; it hears into which folder of the list they go, null: into the one on view.
 */
export function useDrop(onPicked: ((picked: Picked, into: string | null) => void) | null, paste: boolean) {
  const [over, setOver] = useState<{ into: string | null } | null>(null);
  const depth = useRef(0);                      // every child sends its own enter and leave
  const end = () => { depth.current = 0; setOver(null); };
  const put = useRef(onPicked);
  put.current = onPicked;
  useEffect(() => {
    if (!paste) return undefined;
    const pasted = (event: ClipboardEvent) => {
      const files = [...(event.clipboardData?.files ?? [])];
      if (!files.length || !put.current) return;
      event.preventDefault();
      put.current(pickedFiles(files), null);
    };
    document.addEventListener('paste', pasted);
    return () => document.removeEventListener('paste', pasted);
  }, [paste]);
  return {
    over,
    on: {
      onDragEnter: (event: DragEvent) => { if (onPicked && hasFiles(event)) { depth.current += 1; setOver({ into: under(event) }); } },
      onDragLeave: () => { depth.current -= 1; if (depth.current <= 0) end(); },
      // Without this a file that is let go would take the place of the whole app.
      onDragOver: (event: DragEvent) => { if (hasFiles(event)) { event.preventDefault(); event.dataTransfer.dropEffect = onPicked ? 'copy' : 'none'; } },
      onDrop: (event: DragEvent) => {
        if (!hasFiles(event)) return;
        event.preventDefault();
        const into = under(event);
        end();
        if (onPicked) void pickedDrop(event.dataTransfer).then((picked) => onPicked(picked, into));
      },
    },
  };
}
