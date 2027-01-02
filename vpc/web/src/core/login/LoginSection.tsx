/**
 * "Web login" on This app, inside Telegram (ui-shell 4.4): the name and password that any browser can use to look at his
 * PCs. It lies on a PC that is his alone, or on a shared one that stands alone.
 */
import { IconWorld } from '@tabler/icons-react';
import { useCallback, useEffect, useState } from 'react';
import { runAct } from '../act/runAct.tsx';
import { requestUnlock } from '../act/unlock.tsx';
import { Button } from '../kit/Button.tsx';
import { Choice } from '../kit/Fields.tsx';
import { Row, Section } from '../kit/Rows.tsx';
import { Loading } from '../kit/States.tsx';
import { formatTime, formatWhen } from '../lib/format.ts';
import { asVpcError } from '../net/error.ts';
import { findLink, getConfig, getLinks } from '../state/app.ts';
import { useLink, useLinkState, usePc, useTopic } from '../state/hooks.ts';
import { toast } from '../state/overlays.ts';
import type { LoginState } from '../types/login.ts';
import type { PcsTopic } from '../types/pcs.ts';
import { Browsers } from './Browsers.tsx';
import { askPassword } from './SetPassword.tsx';

const DAY = 86_400;

export function LoginSection() {
  const pc = usePc();
  const link = useLink()!;
  const { pinSet, unlocked } = useLinkState();
  const alone = getConfig().pcs.find((one) => !one.shared);
  const [state, setState] = useState<LoginState | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [code, setCode] = useState<{ code: string; until: number } | null>(null);
  const read = useCallback(async () => {
    const [found, why]: [LoginState | null, string | null] = await runAct(link, 'vpc.login.get', {}, { quiet: true }).then((data) => [data as LoginState, null], (error) => [null, asVpcError(error).msg]);
    setState(found);
    setFailed(why);
  }, [link]);
  useEffect(() => { if (unlocked) void read(); }, [unlocked, read]);
  // When a shared PC last heard of the PC of his alone, which holds the login: topic `pcs` says.
  const { data: pcs } = useTopic<PcsTopic>('pcs', undefined, { pause: !unlocked || !pc.shared });

  // The own page of a shared PC lists only itself: its answer names the PC of his alone.
  const holder = state?.belongs_to || (pc.shared && alone && alone.name !== pc.name ? alone.name : null);
  if (holder) {
    const heard = pcs?.peers.find((peer) => peer.name === holder && !peer.online)?.heard;
    const says = heard && Date.now() / 1000 - heard > DAY ? `Is ${holder} gone for good? Take it off under Your PCs; then the web login can be set here.`
      : state?.user ? `${holder} is yours alone. Set the web login there; the one on this PC ends. Take a new password; the old one was typed on a shared PC.`
        : `The web login lies on a PC that is yours alone: ${holder}.`;
    return <Section title="Web login"><Row icon={IconWorld} title="Set it elsewhere" note={says} /></Section>;
  }
  const run = async (id: string, args: object = {}, opts: Parameters<typeof runAct>[3] = {}) => {
    const data = await runAct(link, id, args, opts).catch(() => null);      // runAct has said what went wrong
    await read();
    return data;
  };
  const set = async () => {
    const named = await askPassword(pc, state?.user);
    if (named) await run('vpc.login.set', {}, { secret: named });
  };
  const allow = async () => setCode(await run('vpc.login.allow') as { code: string; until: number } | null);
  /** The other PC takes the passes of this one, and this one gives them: both, or no browser gets in there. */
  const show = async (other: string) => {
    const there = findLink(other)!;
    const rootPub = there.get().ready?.root_pub;
    if (!state) return;
    if (!rootPub) { toast(`${other} is not connected.`, 'warn'); return; }
    // Not by its answer: it has none.
    if (!await runAct(there, 'vpc.login.trust', { host: pc.host, key: state.key, on: true }).then(() => true, () => false)) return;
    await run('vpc.login.show', { host: there.pc.host, root_pub: rootPub });
  };

  if (!pinSet) {
    return <Section title="Web login"><Row icon={IconWorld} title="Set the PIN first" note="The password needs it." end={<Button onClick={() => void requestUnlock(link)}>Set a PIN</Button>} /></Section>;
  }
  if (!unlocked) {
    return <Section title="Web login"><Row icon={IconWorld} title="Unlock to see how it stands." onClick={() => void requestUnlock(link)} /></Section>;
  }
  if (!state) {
    return (
      <Section title="Web login">
        {failed === null ? <Loading count={1} onRetry={() => void read()} />
          : <Row icon={IconWorld} title={failed || 'It could not be read.'} end={<Button onClick={read}>Try again</Button>} />}
      </Section>
    );
  }
  const others = getLinks().filter((one) => one.pc.name !== pc.name);
  const shows = others.filter((one) => state.shows.includes(one.pc.host)).map((one) => one.pc.name);
  return (
    <>
      <Section title="Web login">
        {state.hold ? <Row icon={IconWorld} title="This password lets nobody in any more." end={<Button kind="primary" onClick={() => void set()}>New password</Button>} />
          : !state.set ? <Row icon={IconWorld} title="Not set" note="Anybody can open the address, but gets in only with a code or a number."
            end={<Button kind="primary" onClick={() => void set()}>Set name and password</Button>} />
            : <>
              <Row icon={IconWorld} title={`Name ${state.user}`} end={<Button onClick={() => void set()}>New password</Button>}
                note={[state.since && `since ${formatWhen(state.since)}`, `shows ${[pc.name, ...shows].join(', ')}`].filter(Boolean).join(' · ')} />
              <Choice label="New browsers get control" value={state.control} onChange={(way) => run('vpc.login.control', { way })}
                options={[{ v: 'phone', label: 'after a yes on my phone' }, { v: 'pin', label: 'with the PIN' }]} />
              {/* The password of a shared PC is for itself alone: no other PC takes a pass of it. */}
              {!pc.shared && others.map((one) => (state.shows.includes(one.pc.host)
                // After "Not me" that PC takes no passes any more, and this one does not hear of it: the way back is always there.
                ? <Row key={one.pc.name} title={`Shows ${one.pc.name}`} note={'If "Not me" was pressed for it in the chat, show it again.'} end={<Button onClick={() => void show(one.pc.name)}>Show again</Button>} />
                : <Row key={one.pc.name} title={`Show ${one.pc.name} too?`} end={<Button onClick={() => void show(one.pc.name)}>Show {one.pc.name}</Button>} />
              ))}
              {state.closed_until !== null && (
                <Row title="Let a new browser try for 10 minutes" note={code ? `Type this code in the new browser: ${spaced(code.code)} · until ${formatTime(code.until)}` : undefined}
                  end={<Button onClick={() => void allow()}>Allow</Button>} />
              )}
              <Row title="Switch off" danger onClick={() => void run('vpc.login.off')} />
            </>}
      </Section>
      <Browsers link={link} />
    </>
  );
}

const spaced = (code: string) => code.replace(/(\d{4})(?=\d)/, '$1 ');
