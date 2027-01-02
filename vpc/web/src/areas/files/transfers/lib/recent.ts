import { keep } from '../../../../core/index.ts';
import { keyOf } from '../../lib/refs.ts';
import type { Ref } from '../../types/files.ts';

/** Where files went last from this device (the core's `keep`), for each PC: the question where to begins with it. */
type Recent = { pc?: string; folders: Record<string, Ref[]> };
const PLACE = 'vpc-sent-to';
const KEPT = 3;

export function recent(): Recent {
  try {
    const { pc, folders } = JSON.parse(keep.getItem(PLACE) ?? '{}');
    const good = Object.entries(folders ?? {}).map(([name, list]) => [name, (Array.isArray(list) ? list : []).filter((ref) => typeof ref?.path === 'string').slice(0, KEPT)]);
    return { pc: typeof pc === 'string' ? pc : undefined, folders: Object.fromEntries(good) };
  } catch { return { folders: {} }; }
}

export function remember(pc: string, dir: Ref): void {
  const { folders } = recent();
  const next: Recent = { pc, folders: { ...folders, [pc]: [dir, ...(folders[pc] ?? []).filter((ref) => keyOf(ref) !== keyOf(dir))].slice(0, KEPT) } };
  try { keep.setItem(PLACE, JSON.stringify(next)); } catch { /* the question then begins with Downloads */ }
}
