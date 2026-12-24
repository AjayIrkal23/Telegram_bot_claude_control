import { keepPicture, type useLink } from '../../../core/index.ts';
import { dropPicture } from '../../../core/state/picture.ts';             // only this area ever drops one, so it is not in the core's index
import type { ViewerState } from '../types/view.ts';
import type { Viewer } from '../viewer.ts';

export type Link = NonNullable<ReturnType<typeof useLink>>;
type Sessions = { rows: { locked: boolean; idle_s: number | null }[] };

const EVERY_MS = 10_000;

/** How often the picture of each PC had to go. What was drawn before the last time is never kept again. */
const gone = new WeakMap<Link, number>();
const watched = new WeakMap<Link, () => void>();
const times = (link: Link): number => gone.get(link) ?? 0;

function drop(link: Link): void {
  gone.set(link, times(link) + 1);
  watched.get(link)?.();
  dropPicture(link.pc.name);
}

/** An old value says nothing. The desktop that is shown is the session whose idle time the PC knows; others may have locked theirs. */
function closed(link: Link): boolean {
  const [sessions, guard] = ['sessions', 'guard'].map((topic) => { const { data, stale } = link.topic(topic).get(); return stale ? null : data; });
  const rows = (sessions as Sessions | null)?.rows ?? [];
  const shown = rows.filter(({ idle_s }) => idle_s !== null);
  return (shown.length ? shown : rows).some(({ locked }) => locked) || (guard as { state?: string } | null)?.state === 'locked';
}

/** From the first picture until it goes, wherever he is in the app: on Home nobody else would notice that the desktop was locked. */
function watch(link: Link): void {
  if (watched.has(link)) return;
  const look = () => { if (!link.get().unlocked || closed(link)) drop(link); };
  const ends = [
    link.subscribe(look), link.topic('sessions').subscribe(look),
    ...(link.get().caps.face_guard ? [link.topic('guard').subscribe(look)] : []),
  ];
  watched.set(link, () => { watched.delete(link); ends.forEach((end) => end()); });
}

async function keep(link: Link, canvas: HTMLCanvasElement, turn: number): Promise<void> {
  watch(link);
  if (closed(link)) return;
  await keepPicture(link.pc.name, canvas).catch(() => {});                 // then it stays as it was
  if (turn !== times(link)) dropPicture(link.pc.name);                     // closed while it was being made
}

/**
 * Gives Home and the questions what one viewer shows: now and then while it runs, and when he leaves it. Nothing while the desktop is locked, nobody
 * is logged in, or Face Guard holds the PC. The core keeps it, in memory only, and drops it when the PC locks or forgets this device.
 */
export class Keeper {
  #link: Link;
  #canvas: HTMLCanvasElement;
  #off: () => void;
  #drawn = -1;                       // `times` at the last picture
  #shut = false;
  #at = -Infinity;
  #timer = 0;                        // something was drawn since the last one was kept

  constructor(link: Link, canvas: HTMLCanvasElement, viewer: Viewer) {
    [this.#link, this.#canvas] = [link, canvas];
    this.#off = viewer.subscribe(() => this.#look(viewer.get()));
  }

  /** A new picture has been drawn. */
  painted(): void {
    if (this.#shut) return;
    this.#drawn = times(this.#link);
    if (!this.#timer) this.#timer = window.setTimeout(() => this.#keep(), Math.max(0, this.#at + EVERY_MS - performance.now()));
  }

  /** While the canvas still shows it. */
  stop(): void {
    this.#off();
    if (this.#timer) this.#keep();
  }

  #look({ over, control }: ViewerState): void {
    const shut = control === 'face_guard' || (over !== null && ['locked', 'logout', 'app_locked'].includes(over));
    if (shut && !this.#shut) drop(this.#link);
    this.#shut = shut;
  }

  #keep(): void {
    clearTimeout(this.#timer);
    this.#timer = 0;
    if (this.#drawn !== times(this.#link)) return;
    this.#at = performance.now();
    void keep(this.#link, this.#canvas, this.#drawn);
  }
}
