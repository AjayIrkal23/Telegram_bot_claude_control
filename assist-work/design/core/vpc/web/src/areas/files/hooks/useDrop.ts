import { useRef, useState, type DragEvent } from 'react';
import { toast } from '../../../core/index.ts';

const hasFiles = ({ dataTransfer }: DragEvent): boolean => dataTransfer.types.includes('Files');

/** Files pulled over the page with a mouse. `onFiles` is null where nothing can be put. */
export function useDrop(onFiles: ((files: File[]) => void) | null) {
  const [over, setOver] = useState(false);
  const depth = useRef(0);                      // every child sends its own enter and leave
  const end = () => { depth.current = 0; setOver(false); };
  return {
    over,
    on: {
      onDragEnter: (event: DragEvent) => { if (onFiles && hasFiles(event)) { depth.current += 1; setOver(true); } },
      onDragLeave: () => { depth.current -= 1; if (depth.current <= 0) end(); },
      // Without this a file that is let go would take the place of the whole app.
      onDragOver: (event: DragEvent) => { if (hasFiles(event)) { event.preventDefault(); event.dataTransfer.dropEffect = onFiles ? 'copy' : 'none'; } },
      onDrop: (event: DragEvent) => {
        if (!hasFiles(event)) return;
        event.preventDefault();
        end();
        const items = [...event.dataTransfer.items].filter(({ kind }) => kind === 'file');
        const files = items.filter((item) => !item.webkitGetAsEntry?.()?.isDirectory).map((item) => item.getAsFile()).filter((file) => file !== null);
        if (files.length < items.length) toast('A folder cannot be put here, only files.', 'warn');
        onFiles?.(files);
      },
    },
  };
}
