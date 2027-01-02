/**
 * A new token of the bot (contracts 27.7): checked first at this PC, then set on each PC that he ticks, each with its own
 * PIN. The token stays in this sheet and is gone with it.
 */
import { useEffect, useState } from 'react';
import { runAct } from '../../act/runAct.tsx';
import { useAct } from '../../act/useAct.ts';
import { Button } from '../../kit/Button.tsx';
import { Sheet } from '../../kit/Sheet.tsx';
import { asVpcError } from '../../net/error.ts';
import { holdPage } from '../../state/hold.ts';
import { useAllStates } from '../../state/hooks.ts';
import { inTelegram, openOutside } from '../../telegram/telegram.ts';
import type { BotCheck, PcsTopic } from '../../types/pcs.ts';
import css from './pcs.module.css';
import { connected, linkOf, tokenThere } from './usePcs.ts';

export function NewToken({ data, onClose }: { data: PcsTopic; onClose: () => void }) {
  const act = useAct();
  useAllStates();                                       // a PC that comes back can be ticked
  const [token, setToken] = useState('');
  const [check, setCheck] = useState<BotCheck | null>(null);
  const [says, setSays] = useState('');
  const [take, setTake] = useState(false);
  const [ticks, setTicks] = useState<string[]>([]);
  const [results, setResults] = useState<Record<string, string>>({});
  const all = [{ ...data.me, bot: data.bot }, ...data.peers];
  // A list that changes loads the page anew (30.5): not while a token is typed, or set on one PC after the other.
  const holding = token !== '';
  useEffect(() => (holding ? holdPage() : undefined), [holding]);

  const typed = (value: string) => { setToken(value.trim()); setCheck(null); setSays(''); setResults({}); };
  const ask = async () => {
    setSays('');
    try {
      const found = await act('vpc.bot.check', {}, { secret: { token }, quiet: true }) as BotCheck;
      setCheck(found);
      // `none`: that PC has not said its bot yet, so the id is the list's and may be old. He can tick it himself.
      setTicks(all.filter((pc) => !pc.shared && pc.bot?.id === found.id && pc.bot.state !== 'none' && connected(linkOf(pc.host))).map((pc) => pc.name));
    } catch (error) {
      setSays(asVpcError(error).msg || 'That did not work.');
    }
  };
  const paste = async () => { typed(await navigator.clipboard.readText().catch(() => '')); };
  const set = async () => {
    for (const pc of all.filter((one) => ticks.includes(one.name))) {
      const link = linkOf(pc.host);
      if (!connected(link)) continue;
      const said = await runAct(link, 'vpc.bot.set', take ? { take: true } : {}, { secret: { token }, vars: { name: `@${check!.username}`, note: '' } })
        .then(() => 'has the new token', (error) => (asVpcError(error).code === 'cancelled' ? 'not changed' : asVpcError(error).msg || 'did not take it'));
      setResults((old) => ({ ...old, [pc.name]: said }));
    }
  };

  const ready = check && (!check.webhook || take) && (check.same || check.started);
  return (
    <Sheet open onClose={onClose} title="New token">
      <div className={css.stack}>
      <p className={css.say}>Get it from @BotFather: /mybots, your bot, API Token, Revoke.</p>
      <form className={css.form} onSubmit={(event) => { event.preventDefault(); if (token) void ask(); }}>
        <input type="password" aria-label="Token of the bot" data-autofocus autoComplete="off" spellCheck={false} value={token}
          onChange={(event) => typed(event.target.value)} />
        <div className={css.answers}>
          {!inTelegram && Boolean(navigator.clipboard?.readText) && <Button onClick={paste}>Paste</Button>}
          <Button submit kind={ready ? 'soft' : 'primary'} disabled={!token}>Check</Button>
        </div>
      </form>
      {says && <p className={css.warn} role="alert">{says}</p>}
      {check && (
        <>
          <p className={css.say}>{check.same ? `✓ @${check.username}, the same bot` : `@${check.username}, another bot. The menu button and the chat move to it.`}</p>
          {check.webhook && (
            <label className={css.check}><input type="checkbox" checked={take} onChange={(event) => setTake(event.target.checked)} />
              Another service receives the messages of this bot: {check.webhook}. Take it over</label>
          )}
          {!check.same && !check.started && (
            <div className={css.block}>
              <p className={css.say}>Tap Start in @{check.username} first, then check again.</p>
              <Button onClick={() => openOutside(`https://t.me/${check.username}`)}>Open @{check.username}</Button>
            </div>
          )}
          <fieldset className={css.set}>
            <legend>Set it on</legend>
            {all.map((pc) => {
              const there = connected(linkOf(pc.host));
              return (
                <div key={pc.name}>
                  <label className={css.check}>
                    <input type="checkbox" disabled={!there} checked={ticks.includes(pc.name)}
                      onChange={(event) => setTicks((old) => (event.target.checked ? [...old, pc.name] : old.filter((name) => name !== pc.name)))} />
                    {pc.name}{!there && ' · still has the old token'}
                  </label>
                  {pc.shared && there && <p className={css.note}>{tokenThere(pc.name)}</p>}
                  {results[pc.name] && <p className={css.note} role="status">{pc.name}: {results[pc.name]}</p>}
                </div>
              );
            })}
          </fieldset>
          <Button wide kind="primary" disabled={!ready || !ticks.length} onClick={set}>Set it</Button>
        </>
      )}
      </div>
    </Sheet>
  );
}
