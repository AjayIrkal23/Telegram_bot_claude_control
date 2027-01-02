/** What stands at the end of a row of the settings (KIT.md, AreaDef.Value): a few words from a topic without unlock, or nothing. Services,
 *  containers, logs and users would need the unlock, and a count of the processes is not worth making the PC walk them. */
import { useTopic } from '../../core/index.ts';
import { waitingOf } from '../../core/pages/needs.ts';
import type { Updates } from './types.ts';

export function UpdatesValue() {
  const { data } = useTopic<Updates>('updates');
  if (!data) return null;
  if (data.reboot_required.length) return 'Restart due';
  const { updates: n } = waitingOf(data);
  return n ? `${n} update${n === 1 ? '' : 's'}` : 'Up to date';
}
