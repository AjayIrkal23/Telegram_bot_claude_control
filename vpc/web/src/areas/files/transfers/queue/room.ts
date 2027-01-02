import { formatBytes } from '../../../../core/index.ts';
import { one } from '../../lib/refs.ts';
import type { Ref } from '../../types/files.ts';
import { actOn, isLocked, passes } from '../lib/core.ts';
import { queue, underWay } from './store.ts';

/** Which disk each go fills, by its size in bytes: the PC does not name it, and two disks of one PC are hardly ever equal to the byte. */
const disks = new Map<number, number>();

/**
 * Asks before the first byte whether all of it fits, together with what is on its way to the same disk already. The answer is the sentence for him when it does not,
 * and null when it does. A PC that cannot say it (a folder that only root may enter) refuses a file by itself when it is too large.
 */
export async function roomFor({ pc, dir, root, size, batch }: { pc: string; dir: Ref; root: boolean; size: number; batch: number }): Promise<string | null> {
  let found: { free: number; total: number };
  try { found = await actOn(pc, 'files.room', one('path', dir)); } catch (error) {
    if (passes(error) || isLocked(error) || !root) throw error;
    return null;
  }
  disks.set(batch, found.total);
  const { items, batches } = queue.get();
  const others = batches.filter((other) => other.id !== batch && other.pc === pc && other.state === 'open' && disks.get(other.id) === found.total);
  const before = items.filter((item) => underWay(item) && others.some(({ id }) => id === item.batch)).reduce((sum, item) => sum + item.size - item.sent, 0);
  const wants = size + before;
  // Folders alone need none, however much the others still want.
  return size && wants > found.free ? `Not enough room on ${pc}: ${formatBytes(wants)} to send, ${formatBytes(found.free)} free.` : null;
}
