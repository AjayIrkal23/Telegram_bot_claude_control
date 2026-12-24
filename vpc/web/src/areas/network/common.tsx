import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { Button, ErrorState, Loading, Row, Screen, Section, useAct, usePc, useSession, useTopic, VpcError } from '../../core/index.ts';
import css from './net.module.css';
import type { Net } from './types.ts';
import { internet, main } from './words.ts';

export function useNet() {
  return useTopic<Net>('net');
}

/** Whether the system of this PC has the action: what it does not have is not drawn (contracts 24). */
export function useHas(): (id: string) => boolean {
  const { actions } = useSession();
  return (id) => actions.has(id);
}

/** A query of the PC: asked again when the unlock comes, after a change has ended, and on `reload`. */
export function useQuery<T>(id: string, args: object = {}) {
  const act = useAct();
  const session = useSession();
  const [turn, setTurn] = useState(0);
  const [found, setFound] = useState<{ data: T | null; error: VpcError | null }>({ data: null, error: null });
  const changes = ((session as unknown as { changes?: unknown[] }).changes ?? []).length;
  const key = JSON.stringify(args);
  useEffect(() => {
    let mine = true;
    act(id, args, { quiet: true }).then(
      (data: T) => { if (mine) setFound({ data, error: null }); },
      (error: VpcError) => { if (mine) setFound((old) => ({ data: old.data, error })); },
    );
    return () => { mine = false; };
  // `key` stands for `args`, which is a new object at every render.
  }, [act, id, key, turn, changes, session.unlocked]);
  return { ...found, reload: useCallback(() => setTurn((n) => n + 1), []) };
}

/** What carries the link, above every network page: the connection, its address, the internet, and on tap the address outside. */
export function Status({ net }: { net: Net | null }) {
  const act = useAct();
  const has = useHas();
  const [outside, setOutside] = useState<string | null>(null);
  const port = main(net);
  if (!net) return null;
  const look = async () => {
    const found: { ip: string; colo: string | null } = await act('net.public_ip', {}, { quiet: true });
    setOutside(found.colo ? `${found.ip} (${found.colo})` : found.ip);
  };
  return (
    <Section>
      <Row title={port?.connection ?? 'Not connected'} note={[port?.ip4, internet(net.connectivity)].filter(Boolean).join(' · ')} />
      {has('net.public_ip') && (
        <Row title="Public address" note={outside ?? undefined}
          end={<Button onClick={() => look().catch((error: VpcError) => setOutside(error.msg))}>{outside ? 'Again' : 'Show'}</Button>} />
      )}
    </Section>
  );
}

/** The strip for a page that does not wait for the topic `net` itself. */
export function Strip() {
  const { data } = useNet();
  return data ? <div className={css.above}><Status net={data} /></div> : null;
}

/** A network page: the strip, then what the page shows, with the last values greyed while the PC does not answer. */
export function NetPage({ title, children }: { title: string; children: (net: Net) => ReactNode }) {
  const { data, error, stale } = useNet();
  const pc = usePc();
  return (
    <Screen title={title}>
      {!data && (error ? <ErrorState error={error} /> : <Loading />)}
      {data && (
        <div className={stale ? css.stale : undefined}>
          {stale && <p className={css.note}>These values are old: {pc.name} is not answering.</p>}
          {error && <p className={css.warn}>{error.msg}</p>}
          <Status net={data} />
          <div className={css.block}>{children(data)}</div>
        </div>
      )}
    </Screen>
  );
}

/** A labelled input of a form in a sheet. */
export function Field({ label, value, onChange, type = 'text', inputMode, placeholder, max = 253 }: {
  label: string; value: string; onChange: (value: string) => void; type?: string; inputMode?: 'numeric' | 'decimal' | 'url'; placeholder?: string; max?: number;
}) {
  return (
    <label>{label}
      <input type={type} value={value} onChange={(event) => onChange(event.target.value)} inputMode={inputMode} placeholder={placeholder} maxLength={max}
        autoComplete={type === 'password' ? 'new-password' : 'off'} autoCapitalize="off" autoCorrect="off" spellCheck={false} />
    </label>
  );
}

/** A form in a sheet or a card: Enter does what its button does. Without `send` the button stands elsewhere (a sheet's footer). */
export function Form({ children, onSend, send, disabled }: { children: ReactNode; onSend: () => unknown; send?: string; disabled?: boolean }) {
  // What was refused has been said by the action itself.
  return (
    <form className={css.form} onSubmit={(event) => { event.preventDefault(); if (!disabled) void Promise.resolve(onSend()).catch(() => {}); }}>
      {children}
      {send ? <Button submit kind="primary" disabled={disabled}>{send}</Button> : <button type="submit" hidden />}
    </form>
  );
}
