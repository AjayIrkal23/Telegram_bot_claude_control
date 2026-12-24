import { APP_NAME } from '../name.ts';
import type { ActionMeta } from '../types/registry.ts';
import type { AuditRow } from '../types/devices.ts';

const WORDS: Record<string, string> = {
  start: `${APP_NAME} started`, auth: 'Connected', auth_fail: 'Connection refused', unlock: 'Unlocked', unlock_fail: 'Wrong PIN or passkey',
  lock: 'Locked', lock_all: 'Everything locked', pair: 'New device paired', web_ask: 'A browser asked to connect', web_approve: 'Browser connected',
  web_deny: 'Browser refused', remove: 'Device removed', screen_open: 'Screen opened', screen_close: 'Screen closed', listen: 'Sound of the PC switched on',
  camera: 'Picture taken with the camera', change_kept: 'Change kept', change_reverted: 'Change went back', off: `${APP_NAME} turned off`,
  on: `${APP_NAME} turned on`,
};
const FAILED: Record<string, string> = {
  wrong_pin: 'wrong PIN', wrong_token: 'fingerprint not known', locked_out: 'locked out', refused: 'refused', need_danger: 'needs the PIN',
  need_pin: 'needs the PIN', locked: 'was locked', busy: 'something else was running', failed: 'failed', not_supported: 'not possible here',
  timeout: 'no answer', cancelled: 'cancelled', bad_args: 'not accepted', not_found: 'not found',
};

function plain(value: unknown): string {
  if (value === true) return 'on';
  if (value === false) return 'off';
  if (Array.isArray(value)) return value.map(plain).join(', ');
  if (value && typeof value === 'object') {
    // "on" and "off" alone say nothing, except for the switch that is called so.
    return Object.entries(value).map(([key, one]) => (typeof one === 'boolean' && key !== 'on' ? `${key} ${plain(one)}` : plain(one))).filter(Boolean).join(', ');
  }
  return value === null || value === undefined ? '' : String(value);
}

/** One line of the log: for an action its title and what it was given, for everything else a word of its own (contracts 16). */
export function auditText(row: AuditRow, actions: Map<string, ActionMeta>): { title: string; what: string; failed: boolean } {
  const { act, args, code, ...rest } = row.detail as { act?: string; args?: unknown; code?: string };
  const isAct = row.ev === 'act' || row.ev === 'act_fail' || row.ev === 'use';
  const title = isAct ? actions.get(act ?? '')?.title ?? act ?? 'Action' : WORDS[row.ev] ?? row.ev;
  const failed = row.ev.endsWith('_fail') || row.ev === 'web_deny';
  const why = code ? FAILED[code] ?? code : '';
  return { title, what: [plain(isAct ? args : rest), why].filter(Boolean).join(' · '), failed };
}
