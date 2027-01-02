import type { Bytes } from '../lib/bytes.ts';
import { asVpcError, cancelled, VpcError } from '../net/error.ts';
import { toast } from '../state/overlays.ts';
import type { Link } from '../types/link.ts';
import type { ActionMeta } from '../types/registry.ts';
import type { Proof } from '../types/wire.ts';
import { askHold, askProof, askTap, showRefusal } from './ask.tsx';
import { impact } from './impact.ts';
import { absent, askFor, fill, questionFor, type Question } from './texts.ts';
import { requestUnlock } from './unlock.tsx';

export type ActOpts = {
  vars?: Record<string, string>;
  secret?: object;
  /** The page shows the answer and the error itself, and a locked PC throws `locked` in place of the unlock sheet. */
  quiet?: boolean;
  /** The page shows what went wrong itself, so nothing is said beside it; the unlock and the questions stay. */
  ownError?: boolean;
  /** The page shows what came of it itself, so no line says it once more over its next button. */
  ownEnd?: boolean;
  /** The page's own question for this call, where the words of the registry fit only one of its two answers. */
  before?: string;
  /** The deed in a few words for the button of a `tap` question, which else says the whole question once more. */
  button?: string;
  /** What the action costs, one row each under the question. */
  lines?: Question['lines'];
};
type Inner = ActOpts & {
  /** Asks although the registry does not say so: a settings row marked `tap`. */
  askAs?: 'tap';
  newPin?: Bytes;
};

/** These let somebody in: each needs a proof of its own, whatever `danger_minutes` says (contracts 6.2). */
const ALWAYS_PROVE = new Set(['auth.pin.change', 'vpc.pair.code', 'vpc.web.approve', 'vpc.login.set', 'vpc.login.trust', 'vpc.login.control',
  'vpc.pc.invite', 'vpc.pc.alone', 'vpc.bot.set']);
const GUARDED = new Set(['rev', 'rev-a', 'timed']);

/** Runs one action of the registry with everything that belongs to it. What `useAct` gives to the areas. */
export async function runAct(link: Link, id: string, args: object = {}, opts: Inner = {}): Promise<any> {
  try {
    return await perform(link, id, args as Record<string, unknown>, opts);
  } catch (error) {
    const known = asVpcError(error);
    if (!opts.quiet && !opts.ownError) showError(link, known, id);
    throw known;
  } finally {
    opts.newPin?.fill(0);
  }
}

async function perform(link: Link, id: string, args: Record<string, unknown>, opts: Inner): Promise<any> {
  const { pc } = link;
  const state = link.get();
  if (state.state !== 'ready' && state.state !== 'locked') throw new VpcError('offline', `${pc.name} is not connected.`);
  const known = state.actions.get(id);
  if (!known) throw new VpcError('unknown_action', `${pc.name} does not know "${id}". It may run another version.`);
  const meta = opts.before ? { ...known, before: opts.before } : known;
  const reason = absent(meta.needs, state.caps, pc);
  if (reason) throw new VpcError('not_supported', reason);
  // `settings.set` is guarded for some rows only; `SettingRows` greys those.
  if (GUARDED.has(meta.guard) && id !== 'settings.set' && state.changes.some(({ kind }) => kind !== 'count')) {
    throw new VpcError('busy', 'Keep or undo the change that is waiting first.');
  }
  await unlocked(link, meta, opts);
  const extra = await impact(link, id);
  const vars = { ...opts.vars, ...extra.vars };
  const ask = askFor(meta, pc, args) || opts.askAs || '';
  const question = { ...questionFor(meta, pc, args, vars), lines: opts.lines ?? extra.lines };
  if (ask && !await (ask === 'hold' ? askHold(pc, question) : askTap(pc, { ...question, does: opts.button ?? question.does }))) throw cancelled();
  let data: any;
  try {
    data = await send(link, meta, args, opts);
  } catch (error) {
    const known = asVpcError(error);
    if (known.code === 'need_danger' && known.extra.act) {
      return perform(link, known.extra.act, known.extra.args ?? args, { ...opts, vars: { ...vars, why: known.extra.why ?? '' } });
    }
    // It never left this page: whether it should still happen is his to say (5.4).
    if (known.code === 'not_done' && !opts.quiet && !opts.newPin) {
      const question = { title: 'This was not done.', does: 'Try again', text: `The connection broke before it reached ${pc.name}.` };
      if (await askTap(pc, question)) return perform(link, id, args, opts);
      throw cancelled();
    }
    if (known.code !== 'locked' || opts.quiet) throw known;
    await unlocked(link, meta, opts);           // it ran out while he read the question
    data = await send(link, meta, args, opts);
  }
  if (!opts.quiet && !opts.ownEnd && !meta.job && saysDone(meta, data)) toast(fill(meta.after, pc, args, vars), 'info', pc.name);
  return data;
}

async function unlocked(link: Link, meta: ActionMeta, { quiet }: Inner): Promise<void> {
  if (link.get().unlocked || (meta.level === 'L' && link.get().state === 'ready')) return;
  if (meta.id === 'auth.pin.set' || meta.id === 'vpc.lock_all' || meta.id === 'auth.lock') return;       // these need no unlock at either door
  if (quiet) throw new VpcError('locked', `${link.pc.name} is locked.`);
  if (!await requestUnlock(link)) throw cancelled();
}

/** A change says itself in its bar how it ends, and an answer that carries something is shown by its page. What he does many times a minute
    (it is not logged) says nothing, unless the registry has words for it. */
function saysDone(meta: ActionMeta, data: any): boolean {
  if (data?.change || data?.job) return false;
  return meta.after !== 'Done.' || (meta.log && (!data || data === true || Object.keys(data).length === 0));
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
  return askProof(link, questionFor(meta, link.pc, args as Record<string, unknown>, vars), (proof) => link.root(meta.id, args, { ...extras(), ...proof }));
}

/** What the PC did not do when it answered with a failure. A lost line says nothing of that, so only these two codes. */
const NOT_DONE: Record<string, string> = { 'power.reboot': 'did not restart', 'power.off': 'was not switched off' };

/** Never a bare code: what the PC refuses stands in a sheet with its reason, the rest is one line. */
function showError({ pc }: Link, error: VpcError, id: string): void {
  if (error.code === 'cancelled' || error.code === 'locked') return;
  if (error.code === 'refused' || error.code === 'not_supported' || error.code === 'need_danger') return void showRefusal(pc, error);
  const undone = (error.code === 'failed' || error.code === 'busy') && NOT_DONE[id];
  // "That did not work." is all that vpc-root has for its own trouble: then the next step stands there.
  const why = error.msg && error.msg !== 'That did not work.' ? error.msg : 'Try again.';
  toast(undone ? `${pc.name} ${undone}. ${why}` : error.msg || `${pc.name} could not do that.`, 'warn', pc.name);
}
