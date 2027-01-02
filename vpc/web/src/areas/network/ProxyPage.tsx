import { useState } from 'react';
import { Section, Segmented, TextRow, useAct, usePc } from '../../core/index.ts';
import { NetPage, useHas, useUntil } from './common.tsx';
import css from './net.module.css';
import type { Proxy } from './types.ts';

export function ProxyPage() {
  return <NetPage title="Proxy">{(net) => <Settings proxy={net.proxy} />}</NetPage>;
}

const KINDS = [{ key: 'http', label: 'HTTP' }, { key: 'https', label: 'HTTPS' }, { key: 'socks', label: 'SOCKS' }] as const;

const MODES = [{ v: 'none', label: 'None' }, { v: 'manual', label: 'Manual' }, { v: 'auto', label: 'Automatic' }] as const;

/** Each value is saved by itself; the PC leaves the others as they are. */
function Settings({ proxy }: { proxy: Proxy | null }) {
  const act = useAct();
  const pc = usePc();
  const has = useHas();
  const until = useUntil(proxy);
  const [asked, setAsked] = useState<Proxy['mode'] | null>(null);
  if (!has('net.proxy.set')) return null;
  if (!proxy) return <p className={css.note}>{pc.name} has no desktop settings for a proxy.</p>;
  const save = async (key: Exclude<keyof Proxy, 'mode'>, typed: string) => {
    const [before, value] = [proxy[key], typed.trim()];             // the keyboard of a phone leaves a space behind a word
    if (value === before) return;
    await act('net.proxy.set', { mode: proxy.mode, [key]: value });
    await until((now) => now?.[key] !== before);                    // the PC may write it in its own way
  };
  const turn = async (mode: Proxy['mode']) => {
    if (asked) return;
    setAsked(mode);
    try {
      await act('net.proxy.set', { mode });
      await until((now) => now?.mode === mode);
    } catch { /* the action has said it */ } finally {
      setAsked(null);
    }
  };
  return (
    <Section note="This is the proxy of the desktop's programs. This app does not use it.">
      <div className={css.pad}>
        <Segmented label="Proxy" value={proxy.mode} onChange={(mode) => { void turn(mode); }}
          options={MODES.map(({ v, label }) => ({ v, label: asked === v ? <span className={css.ring} aria-hidden="true" /> : label, name: label }))} />
      </div>
      <div className={css.fields}>
        {proxy.mode === 'manual' && KINDS.map(({ key, label }) => (
          <TextRow key={key} label={`${label} (name:port)`} value={proxy[key]} onSave={(value) => save(key, value)} maxLength={260} />
        ))}
        {proxy.mode === 'auto' && <TextRow label="Address of the settings file" value={proxy.url} onSave={(url) => save('url', url)} inputMode="url" maxLength={400} />}
      </div>
    </Section>
  );
}
