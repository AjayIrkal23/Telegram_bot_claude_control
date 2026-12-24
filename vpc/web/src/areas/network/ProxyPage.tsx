import { Section, Segmented, TextRow, useAct, usePc } from '../../core/index.ts';
import { NetPage, useHas } from './common.tsx';
import css from './net.module.css';
import type { Proxy } from './types.ts';

export function ProxyPage() {
  return <NetPage title="Proxy">{(net) => <Settings proxy={net.proxy} />}</NetPage>;
}

const KINDS = [{ key: 'http', label: 'HTTP' }, { key: 'https', label: 'HTTPS' }, { key: 'socks', label: 'SOCKS' }] as const;

/** Each value is saved by itself; the PC leaves the others as they are. */
function Settings({ proxy }: { proxy: Proxy | null }) {
  const act = useAct();
  const pc = usePc();
  const has = useHas();
  if (!has('net.proxy.set')) return null;
  if (!proxy) return <p className={css.note}>{pc.name} has no desktop settings for a proxy.</p>;
  const save = (args: object) => act('net.proxy.set', { mode: proxy.mode, ...args });
  return (
    <Section note="This is the proxy of the desktop's programs. This app does not use it.">
      <div className={css.pad}>
        <Segmented label="Proxy" value={proxy.mode} onChange={(mode) => { act('net.proxy.set', { mode }).catch(() => {}); }}
          options={[{ v: 'none', label: 'None' }, { v: 'manual', label: 'Manual' }, { v: 'auto', label: 'Automatic' }]} />
      </div>
      {proxy.mode === 'manual' && KINDS.map(({ key, label }) => (
        <TextRow key={key} label={`${label} (name:port)`} value={proxy[key]} onSave={(value) => save({ [key]: value })} maxLength={260} />
      ))}
      {proxy.mode === 'auto' && <TextRow label="Address of the settings file" value={proxy.url} onSave={(url) => save({ url })} inputMode="url" maxLength={400} />}
    </Section>
  );
}
