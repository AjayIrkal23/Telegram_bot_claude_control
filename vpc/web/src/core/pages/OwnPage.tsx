import { hasOwnPage } from '../state/app.ts';
import { useLinkState, useTopicState } from '../state/hooks.ts';
import type { DeviceRow } from '../types/devices.ts';
import type { Link } from '../types/link.ts';

/**
 * While the first PC is off, only the page of the other one loads, and for the phone that is another origin with a key of its
 * own. True when that is still to be done; null while the PC has not said, which needs the unlock. Home says it, Paired devices does it.
 */
export function useOwnPageMissing(link: Link): boolean | null {
  const { unlocked } = useLinkState(link.pc.name);
  const need = hasOwnPage(link.pc) && window.location.host !== link.pc.host;
  const { data } = useTopicState('devices', {}, { pc: link.pc.name, pause: !need || !unlocked });
  if (!need || !data) return need ? null : false;
  return !(data as { rows: DeviceRow[] }).rows.some((row) => row.phone && row.origin === `https://${link.pc.host}`);
}
