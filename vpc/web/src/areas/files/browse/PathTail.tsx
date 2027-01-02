import { useLayoutEffect, useRef } from 'react';
import css from './head.module.css';

type Room = { scrollWidth: number; clientWidth: number };

/** Writes the path into `text`. One that has not the room loses whole folders at its left and then begins with "…/". */
export function fitPath(text: { textContent: string | null }, room: Room, path: string): void {
  const sign = path.includes('\\') ? '…\\' : '…/';
  const parts = path.split(/(?<=[\\/])/);
  text.textContent = path;
  for (let i = 1; i < parts.length && room.scrollWidth > room.clientWidth; i += 1) text.textContent = sign + parts.slice(i).join('');
}

/** A path in one line. `inline`: words stand before it in the same line, and that line is the room. Without it the path is a box of its own. */
export function PathTail({ path, inline }: { path: string; inline?: boolean }) {
  const box = useRef<HTMLSpanElement>(null);
  useLayoutEffect(() => {
    const at = box.current!;
    const line = at.parentElement!;
    const fit = () => fitPath(at, inline ? line : at, path);
    fit();
    // The width of the line does not hang on what is written here, so it is the one to watch.
    const watch = new ResizeObserver(fit);
    watch.observe(line);
    return () => watch.disconnect();
  }, [path, inline]);
  return <span ref={box} className={inline ? undefined : css.path} data-cut={inline ? undefined : true} />;
}
