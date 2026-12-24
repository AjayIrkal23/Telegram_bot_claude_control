import { useState, type DragEvent } from 'react';
import type { Desk } from '../work/desk.ts';
import { TAB } from './Tabs.tsx';

/** A tab that he draws to the right half of the text stands beside the other one from then on. */
export function useDropBeside(desk: Desk, on: boolean) {
  const [half, setHalf] = useState(false);
  const right = (event: DragEvent) => {
    if (!on || !event.dataTransfer.types.includes(TAB)) return false;
    const { left, width } = event.currentTarget.getBoundingClientRect();
    return event.clientX > left + width / 2;
  };
  return {
    half,
    handlers: {
      onDragOver: (event: DragEvent) => { const now = right(event); if (now) { event.preventDefault(); event.dataTransfer.dropEffect = 'move'; } setHalf(now); },
      onDragLeave: (event: DragEvent) => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setHalf(false); },
      onDrop: (event: DragEvent) => {
        const now = right(event);
        setHalf(false);
        if (!now) return;
        event.preventDefault();
        desk.openBeside(event.dataTransfer.getData(TAB));
      },
    },
  };
}
