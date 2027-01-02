import { formatClock } from '../lib/format.ts';
import { APP_NAME } from '../name.ts';
import type { ActionMeta } from '../types/registry.ts';
import type { AuditRow } from '../types/devices.ts';

const WORDS: Record<string, string> = {
  start: `${APP_NAME} started`, auth: 'Connected', auth_fail: 'Connection refused', unlock: 'Unlocked', unlock_fail: 'Wrong PIN or passkey',
  login: 'Signed in with the password', login_fail: 'Sign-in refused',
  lock: 'Locked', lock_all: 'Everything locked', pair: 'New device paired', web_ask: 'A browser asked to connect', web_approve: 'Browser connected',
  web_deny: 'Browser refused', remove: 'Device removed', screen_open: 'Screen opened', screen_close: 'Screen closed', listen: 'Sound of the PC switched on',
  camera: 'Picture taken with the camera', change_kept: 'Change kept', change_reverted: 'Change went back', off: `${APP_NAME} turned off`,
  on: `${APP_NAME} turned on`, talk_open: 'Talk started', talk_close: 'Talk ended',
  signout: 'Signed out', pc_join: 'A PC joined', join_try: 'A joining was refused', pc_leave: 'A PC left',
  invite: 'Invitation made', bot_token: 'New token of the bot', pc_name: 'A PC has a new name',
};
/** Why a talk with the room was over (contracts 14.6). His own end needs no word. */
const TALK_ENDS: Record<string, string> = {
  ended: '', ended_here: 'ended at the PC', device: 'device unplugged', no_tone: 'no tone', no_notice: 'no notice',
  paused: 'app in the background', lost: 'line lost', quiet: 'not touched for 15 minutes', moved: 'went on over a new line', failed: 'failed',
};
const FAILED: Record<string, string> = {
  wrong_pin: 'wrong PIN', wrong_token: 'fingerprint not known', wrong_login: 'wrong name or password', locked_out: 'locked out', refused: 'refused',
  need_danger: 'needs the PIN', need_pin: 'needs the PIN', need_pin_setup: 'no PIN is set', locked: 'was locked', busy: 'something else was running',
  failed: 'failed', not_supported: 'not possible here', timeout: 'no answer', cancelled: 'cancelled', bad_args: 'not accepted', not_found: 'not found',
  unknown_device: 'device not known', bad_signature: 'the key of the device does not fit', bad_init_data: 'Telegram sign-in too old',
  not_owner: 'another Telegram account', door_closed: 'browser door closed', revoked: 'was removed', changed: 'its code changed',
  pass_refused: 'sign in again at the other PC', unknown_action: 'not known there', need_signed: 'was not signed', login_held: 'held since "Not me"',
  need_phone: 'not confirmed on the phone yet', not_shown: 'not shown by the login PC', clock_wrong: 'the clock was not set', void: 'invitation no longer valid',
};
/** What the PC writes about itself in single words. Ids say nothing to him, and what was tried stands in the title. */
const VALUES: Record<string, Record<string, string>> = {
  door: { tg: 'Telegram', web: 'browser' },
  platform: { android: 'Android', ios: 'iPhone or iPad', tdesktop: 'computer', weba: 'browser', webk: 'browser', browser: 'browser' },
  by: { pin: 'PIN', bio: 'fingerprint', passkey: 'passkey', code: '' },
  reason: { idle: 'not used for a while', expired: 'its time was over' },
  why: FAILED,
};
const HIDDEN = new Set(['device', 'req', 'count', 'more']);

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

/** Events whose details are switches and addresses: said in words of their own. */
const SAID: Record<string, (detail: Record<string, unknown>) => unknown[]> = {
  signout: ({ why, everywhere }) => [why, everywhere === true && 'on all PCs'],
  invite: ({ bot, login }) => [bot === true && 'with the bot', login === true && 'seen after the web login'],
  bot_token: ({ username, same }) => [username && `@${username}`, same === true ? 'the same bot' : 'another bot'],
  pc_join: ({ name }) => [name],
  pc_name: ({ name, was }) => [`${was} is ${name} now`],
  pc_leave: ({ name, why }) => [name, why],
  join_try: ({ code }) => [FAILED[String(code)] ?? code],
};

/** The count line of what the log left out (contracts 16): {more: how many}. */
const andMore = (more: unknown): string => (more ? `and ${plain(more)} more` : '');

/** The details of an event of the PC itself. */
function own(ev: string, detail: Record<string, unknown>): string {
  // A count line holds only {more}: whatever the event is, its number is all there is to say.
  if (SAID[ev] && !detail.more) return SAID[ev](detail).filter(Boolean).join(', ');
  const { count, more } = detail;
  const words = Object.entries(detail).filter(([key]) => !HIDDEN.has(key) && !(key === 'what' && ev === 'auth_fail'))
    .map(([key, value]) => {
      if (ev === 'talk_close' && key === 'seconds') return formatClock(Number(value));
      return (ev === 'talk_close' && key === 'why' ? TALK_ENDS : VALUES[key])?.[String(value)] ?? plain(value);
    });
  if (typeof count === 'number' && count > 1) words.push(`${count} times`);
  words.push(andMore(more));
  return [...new Set(words)].filter(Boolean).join(', ');
}

/** One line of the log: for an action its title and what it was given, for everything else a word of its own (contracts 16). */
export function auditText(row: AuditRow, actions: Map<string, ActionMeta>): { title: string; what: string; failed: boolean } {
  const { act, args, code, ...rest } = row.detail as { act?: string; args?: unknown; code?: string };
  const isAct = row.ev === 'act' || row.ev === 'act_fail' || row.ev === 'use';
  const failed = row.ev.endsWith('_fail') || row.ev === 'web_deny';
  // Signed like an action, though the registry has none of that name (contracts 6.2).
  const known = act === 'passkey_register' ? (failed ? 'Passkey refused' : 'Passkey added') : actions.get(act ?? '')?.title;
  // "?": what was signed could not be read, so there is no id to show.
  const title = isAct ? known ?? (act && act !== '?' ? act : 'An action') : WORDS[row.ev] ?? row.ev;
  const why = code ? FAILED[code] ?? code : '';
  const said = isAct ? [plain(args), andMore((rest as { more?: unknown }).more)] : [own(row.ev, rest)];
  return { title, what: [...said, why].filter(Boolean).join(' · '), failed };
}
