import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { Button, Row, Screen, Section, useAct, useLinkState, usePc, useSession, VpcError } from '../../core/index.ts';
import { useAway } from '../devices/common.tsx';
import { Silent } from '../overview/Silent.tsx';
import { Unread } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { Trouble } from '../system/Trouble.tsx';
import css from './net.module.css';
import type { Net } from './types.ts';
import { internet, main } from './words.ts';

export function useNet() {
  return useAsked<Net>('net');
}

/** What goes through `nmcli` (vpc/root/verbs/nmcli.py, THROUGH_NM): a PC without NetworkManager refuses each of these. */
const THROUGH_NM = ['net.device.set', 'net.wifi.', 'net.airplane_for', 'net.hotspot.', 'net.ip.set', 'net.dns.set', 'net.ipv6.set', 'net.mac.set',
  'net.autoconnect', 'net.metered', 'net.vpn.'];

/** Whether this PC can do the action: what its system does not have (contracts 24) or would refuse (contracts 29) is not drawn. */
export function useHas(): (id: string) => boolean {
  const { actions, caps } = useSession();
  return (id) => actions.has(id) && !(caps.nm === false && THROUGH_NM.some((one) => id.startsWith(one)));
}

/**
 * A query of the PC: asked again when the connection or the unlock comes, at every step of a change with a way back (the PC
 * applies it after its answer, and may take it back), and on `reload`. What was found for other arguments is not shown.
 */
export function useQuery<T>(id: string, args: object = {}) {
  const act = useAct();
  const pc = usePc();
  const { changes, unlocked, state } = useLinkState();
  const key = JSON.stringify(args);
  const step = changes.map((change) => `${change.id} ${change.state}`).join();
  const [found, setFound] = useState<{ key: string; data: T | null; error: VpcError | null }>({ key, data: null, error: null });
  const latest = useRef(0);                 // an answer that comes after a later question is dropped
  const reload = useCallback(() => {
    const mine = ++latest.current;
    return act(id, args, { quiet: true }).then(
      (data: T) => { if (mine === latest.current) setFound({ key, data, error: null }); },
      (error: VpcError) => { if (mine === latest.current) setFound((old) => ({ key, data: old.key === key ? old.data : null, error })); },
    );
  // `key` stands for `args`, which is a new object at every render.
  }, [act, id, key]);
  useEffect(() => { if (state === 'ready') void reload(); }, [reload, step, unlocked, state]);
  // A locked browser may ask nothing, and what it had seen before is not shown any more.
  if (state === 'locked') return { data: null, error: new VpcError('locked', `${pc.name} is locked.`), reload };
  return found.key === key ? { data: found.data, error: found.error, reload } : { data: null, error: null, reload };
}

const SHOWN_MS = 10_000;

/**
 * An action answers before the topic has its new value, by up to a turn of five seconds. A control that waits for `until(...)`
 * after its action works until the value is there, in place of jumping back to the old one. A PC that never shows it holds
 * nothing up for longer than ten seconds.
 */
export function useUntil<T>(value: T): (there: (now: T) => boolean) => Promise<void> {
  const latest = useRef(value);
  const looks = useRef(new Set<() => void>());
  useEffect(() => {
    latest.current = value;
    looks.current.forEach((look) => look());
  }, [value]);
  return useCallback((there) => new Promise((done) => {
    const end = () => { clearTimeout(timer); looks.current.delete(look); done(); };
    const look = () => { if (there(latest.current)) end(); };
    const timer = window.setTimeout(end, SHOWN_MS);
    looks.current.add(look);
    look();
  }), []);
}

/** `ErrorState` then says that the PC is locked, with the button for it. A page of several parts says that once. */
export const isShut = (error: VpcError | null): boolean => error?.code === 'locked' || error?.code === 'need_pin_setup';

/** What went wrong with values that are still on view. `stale`: they are old, which is said here only while `Silent` does not say it. */
export function Failed({ error, again, stale }: { error: VpcError | null; again: () => void; stale?: boolean }) {
  const { state } = useSession();
  return (
    <>
      {error && stale && state !== 'offline' && <p className={css.note}>These values are old.</p>}
      <Trouble error={error} again={again} />
    </>
  );
}

const WRITTEN = 'textarea, input:not([type=range], [type=checkbox], [type=radio], [type=file])';

/**
 * While the PC does not answer nothing can be asked of it, and `Silent` says why: one word greys every control in here. Not under his
 * hands: a field that is switched off loses the cursor and closes the keyboard, and a line can be away for three seconds.
 */
export function Held({ children }: { children: ReactNode }) {
  const away = useAway();
  const [writes, setWrites] = useState(false);
  return (
    <fieldset className={css.held} disabled={away && !writes} onFocus={({ target }) => setWrites(target.matches(WRITTEN))} onBlur={() => setWrites(false)}>
      {children}
    </fieldset>
  );
}

/** What carries the link, above every network page: the connection, its address, the internet, and on tap the address outside. */
export function Status({ net }: { net: Net | null }) {
  const act = useAct();
  const has = useHas();
  const [outside, setOutside] = useState<{ link: string; text: string } | null>(null);
  const port = main(net);
  if (!net) return null;
  // Another port, address or WARP: the address outside that was asked before is not the one of now.
  const link = `${port?.iface} ${port?.ip4} ${net.warp}`;
  const shown = outside?.link === link ? outside.text : null;
  const look = async () => {
    try {
      const found: { ip: string; colo: string | null } = await act('net.public_ip', {}, { quiet: true });
      setOutside({ link, text: found.colo ? `${found.ip} (${found.colo})` : found.ip });
    } catch (error) {
      setOutside({ link, text: (error as VpcError).msg });
    }
  };
  return (
    <Section>
      <Row title={port?.connection ?? port?.iface ?? 'Not connected'} note={[port?.ip4, internet(net.connectivity)].filter(Boolean).join(' · ')} />
      {has('net.public_ip') && <Row title="Public address" note={shown ?? undefined} end={<Button onClick={look}>{shown ? 'Again' : 'Show'}</Button>} />}
    </Section>
  );
}

/** The strip for a page that does not wait for the topic `net` itself. */
export function Strip() {
  const { data } = useNet();
  return data ? <div className={css.above}><Held><Status net={data} /></Held></div> : null;
}

/** A network page: the strip, then what the page shows, with the last values greyed while they are old. `nm`: it changes through NetworkManager. */
export function NetPage({ title, nm, children }: { title: string; nm?: boolean; children: (net: Net) => ReactNode }) {
  const { data, error, stale, again } = useNet();
  const { state, caps } = useSession();
  const pc = usePc();
  return (
    <Screen title={title}>
      {!data && <Unread error={error} again={again} />}
      {data && <Silent />}
      {data && (
        <div className={stale ? css.stale : undefined}>
          {error && state !== 'offline' && <div className={css.above}><Failed error={error} again={again} stale={stale} /></div>}
          <Held>
            <Status net={data} />
            {nm && caps.nm === false && <p className={css.note}>{pc.name} manages its network with systemd-networkd; that is changed at the PC.</p>}
            <div className={css.block}>{children(data)}</div>
          </Held>
        </div>
      )}
    </Screen>
  );
}

/**
 * The first rows of a list that may have hundreds (girni has 170 open ports), and the button for all of them, so that what
 * stands below the list stays within reach.
 */
export function useFirst<T>(rows: T[], most = 12): [T[], ReactNode] {
  const [all, setAll] = useState(false);
  if (all || rows.length <= most) return [rows, null];
  return [rows.slice(0, most), <div className={css.buttons}><Button onClick={() => setAll(true)}>Show all {rows.length}</Button></div>];
}

/** A labelled input of a form in a sheet. What is longer than it takes is cut to `max`, and the field says so: the browser would cut it without a word. */
export function Field({ label, value, onChange, type = 'text', inputMode, placeholder, max = 253 }: {
  label: string; value: string; onChange: (value: string) => void; type?: string; inputMode?: 'numeric' | 'decimal' | 'url'; placeholder?: string; max?: number;
}) {
  const [cut, setCut] = useState(false);
  const id = useId();
  const typed = (text: string) => { setCut(text.length > max); onChange(text.slice(0, max)); };
  return (
    <div>
      <label>{label}
        <input type={type} value={value} onChange={(event) => typed(event.target.value)} inputMode={inputMode} placeholder={placeholder} aria-describedby={cut ? id : undefined}
          autoComplete={type === 'password' ? 'new-password' : 'off'} autoCapitalize="off" autoCorrect="off" spellCheck={false} />
      </label>
      {cut && <p id={id} className={css.note} role="status">Too long: {max} characters fit here, the rest is left out.</p>}
    </div>
  );
}

/**
 * A form in a sheet or a card: Enter does what its button does. Until `onSend` has ended it works and takes no second press.
 * Without `send` the button stands elsewhere (a sheet's footer).
 */
export function Form({ children, onSend, send, disabled }: { children: ReactNode; onSend: () => unknown; send?: string; disabled?: boolean }) {
  const [busy, setBusy] = useState(false);
  const sending = useRef(false);            // two presses may come before React has drawn the first
  const submit = async () => {
    if (disabled || sending.current) return;
    sending.current = true;
    setBusy(true);
    try {
      await onSend();
    } catch (error) {
      if (!(error instanceof VpcError)) console.error(error);       // what the PC refused has been said by the action itself
    } finally {
      sending.current = false;
      setBusy(false);
    }
  };
  return (
    <form className={css.form} onSubmit={(event) => { event.preventDefault(); void submit(); }}>
      {children}
      {send ? <Button submit kind="primary" busy={busy} disabled={disabled}>{send}</Button> : <button type="submit" hidden />}
    </form>
  );
}
