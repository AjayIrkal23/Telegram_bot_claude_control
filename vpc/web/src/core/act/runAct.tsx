import type { Bytes } from '../lib/bytes.ts';
import { asVpcError, cancelled, VpcError } from '../net/error.ts';
import { toast } from '../state/overlays.ts';
import type { Link } from '../types/link.ts';
import type { ActionMeta } from '../types/registry.ts';
import type { Proof } from '../types/wire.ts';
import { askHold, askProof, askTap, showRefusal } from './ask.tsx';
import { impact } from './impact.ts';
import { absent, askFor, fill, questionFor } from './texts.ts';
import { requestUnlock } from './unlock.tsx';

export type ActOpts = {
  vars?: Record<string, string>;
  secret?: object;
  /** The page shows the answer and the error itself, and a locked PC throws `locked` in place of the unlock sheet. */
  quiet?: boolean;
};
type Inner = ActOpts & {
  /** Asks although the registry does not say so: a settings row marked `tap`. */
  askAs?: 'tap';
  newPin?: Bytes;
};

/** These let somebody in: each needs a proof of its own, whatever `danger_minutes` says (contracts 6.2). */
const ALWAYS_PROVE = new Set(['auth.pin.change', 'vpc.pair.code', 'vpc.web.approve']);
const GUARDED = new Set(['rev', 'rev-a', 'timed']);

/** Runs one action of the registry with everything that belongs to it. What `useAct` gives to the areas. */
export async function runAct(link: Link, id: string, args: object = {}, opts: Inner = {}): Promise<any> {
  try {
    return await perform(link, id, args as Record<string, unknown>, opts);
  } catch (error) {
    const known = asVpcError(error);
    if (!opts.quiet) showError(link, known);
    throw known;
  } finally {
    opts.newPin?.fill(0);
  }
}

async function perform(link: Link, id: string, args: Record<string, unknown>, opts: Inner): Promise<any> {
  const { pc } = link;
  const state = link.get();
  if (state.state !== 'ready' && state.state !== 'locked') throw new VpcError('offline', `${pc.name} is not connected.`);
  const meta = state.actions.get(id);
  if (!meta) throw new VpcError('unknown_action', `${pc.name} does not know "${id}". It may run another version.`);
  const reason = absent(meta.needs, state.caps, pc);
  if (reason) throw new VpcError('not_supported', reason);
  // `settings.set` is guarded for some rows only; `SettingRows` greys those.
  if (GUARDED.has(meta.guard) && id !== 'settings.set' && state.changes.some(({ kind }) => kind !== 'count')) {
    throw new VpcError('busy', 'Keep or undo the change that is waiting first.');
  }
  await unlocked(link, meta, opts);
  const extra = await impact(link, id, opts.vars);
  const vars = { ...opts.vars, ...extra.vars };
  const ask = askFor(meta, pc, args) || opts.askAs || '';
  const question = { ...questionFor(meta, pc, args, vars), lines: extra.lines };
  if (ask && !await (ask === 'hold' ? askHold(pc, question) : askTap(pc, question))) throw cancelled();
  let data: any;
  try {
    data = await send(link, meta, args, opts);
  } catch (error) {
    const known = asVpcError(error);
    if (known.code === 'need_danger' && known.extra.act) {
      return perform(link, known.extra.act, known.extra.args ?? args, { ...opts, vars: { ...vars, why: known.extra.why ?? '' } });
    }
    if (known.code !== 'locked' || opts.quiet) throw known;
    await unlocked(link, meta, opts);           // it ran out while he read the question
    data = await send(link, meta, args, opts);
  }
  if (!opts.quiet && meta.log && !meta.job && saysDone(meta, data)) toast(fill(meta.after, pc, args, vars), 'info', pc.name);
  return data;
}

async function unlocked(link: Link, meta: ActionMeta, { quiet }: Inner): Promise<void> {
  if (link.get().unlocked || (meta.level === 'L' && link.get().state === 'ready')) return;
  if (meta.id === 'auth.pin.set' || meta.id === 'vpc.lock_all' || meta.id === 'auth.lock') return;       // these need no unlock at either door
  if (quiet) throw new VpcError('locked', `${link.pc.name} is locked.`);
  if (!await requestUnlock(link)) throw cancelled();
}

/** A change says itself in its bar how it ends, and an answer that carries something is shown by its page. */
function saysDone(meta: ActionMeta, data: any): boolean {
  if (data?.change || data?.job) return false;
  return meta.after !== 'Done.' || !data || data === true || Object.keys(data).length === 0;
}

async function send(link: Link, meta: ActionMeta, args: object, { secret, newPin, vars }: Inner): Promise<any> {
  // A copy for each try: the seal wipes what it is given, and a wrong PIN is typed again.
  const extras = (): Proof => ({ ...(secret ? { secret } : {}), ...(newPin ? { new_pin: newPin.slice() } : {}) });
  if (meta.level !== 'D') {
    return meta.by === 'R' ? link.root(meta.id, args, secret || newPin ? extras() : undefined) : link.request(meta.id, args);
  }
  if (Number(link.get().switches.danger_minutes ?? 0) > 0 && !ALWAYS_PROVE.has(meta.id)) {
    try {
      return await link.root(meta.id, args, extras());
    } catch (error) {
      if (asVpcError(error).code !== 'need_pin') throw error;
    }
  }
  return askProof(link, questionFor(meta, link.pc, args as Record<string, unknown>, vars).title, (proof) => link.root(meta.id, args, { ...extras(), ...proof }));
}

/** Never a bare code: what the PC refuses stands in a sheet with its reason, the rest is one line. */
function showError({ pc }: Link, error: VpcError): void {
  if (error.code === 'cancelled' || error.code === 'locked') return;
  if (error.code === 'refused' || error.code === 'not_supported' || error.code === 'need_danger') void showRefusal(pc, error);
  else toast(error.msg || `${pc.name} could not do that.`, 'warn', pc.name);
}
