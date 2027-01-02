/** What stands at the end of a row of the settings (KIT.md, AreaDef.Value): a few words from a topic without unlock, or nothing. The other
 *  pages of this area have no such topic. */
import { useTopic } from '../../core/index.ts';
import type { Identity } from '../system/types.ts';
import type { Displays, Guard } from './types.ts';

export function DisplaysValue() {
  const { data } = useTopic<Displays>('displays');
  const on = data?.monitors.filter((monitor) => monitor.enabled) ?? [];
  if (on.length > 1) return `${on.length} monitors`;
  const mode = on[0]?.modes.find(({ id }) => id === on[0].mode);
  return mode ? `${mode.w} × ${mode.h}` : null;
}

export function NotificationsValue() {
  const dnd = useTopic<Displays>('displays').data?.dnd;
  if (typeof dnd !== 'boolean') return null;                       // the PC says it only after the unlock
  return dnd ? 'Do not disturb' : 'On';
}

export function AboutValue() {
  return useTopic<Identity>('identity').data?.os ?? null;
}

export function GuardValue() {
  const state = useTopic<Guard>('guard').data?.state;
  return state ? state[0].toUpperCase() + state.slice(1) : null;
}
