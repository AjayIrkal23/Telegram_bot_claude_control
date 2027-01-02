import { Button, formatWhen, go, openOutside, useAct, usePc, useSession, useSystem } from '../../../core/index.ts';
import css from '../claude.module.css';
import { useClear, useStopping } from '../hooks/useClaude.ts';
import { hasArea } from '../lib/reach.ts';
import { STOPPING } from '../lib/words.ts';
import type { SessionDetail } from '../types/claude.ts';
import { Output } from './Output.tsx';

type Props = {
  detail: SessionDetail;
  /** What a start has just brought; without it since when it runs. */
  says?: string;
  /** Asks once more for a link that did not come in time; `looking`: the PC does it now. */
  onLook?: () => Promise<void>;
  looking?: boolean;
};

/** One session that is there: its link, its screen, and the way to end it. One that has ended by itself can be cleared. */
export function Running({ detail, says, onLook, looking }: Props) {
  const { key, label, dead, since, url, tail } = detail;
  const pc = usePc();
  const act = useAct();
  const clear = useClear();
  const words = useSystem();
  const { state, actions } = useSession();
  const stopping = useStopping(key) && !dead;
  const off = state !== 'ready' || stopping;
  const stands = dead ? 'Claude has ended here.' : stopping ? STOPPING : says ?? (since ? `Running since ${formatWhen(since)}.` : 'Running.');
  return (
    <>
      <p className={css.says} role="status">{stands}</p>
      {!dead && !url && !stopping && <p className={css.quiet}>In the Claude app, open Code › {label}.</p>}
      <div className={css.buttons}>
        {url && !dead && <Button kind="primary" disabled={stopping} onClick={() => openOutside(url)}>Open in Claude</Button>}
        {!url && !dead && onLook && actions.has('claude.open') && <Button busy={looking} disabled={off} onClick={onLook}>Look again</Button>}
        {hasArea('terminal') && actions.has('term.attach') && (
          <Button disabled={state !== 'ready'} onClick={() => go([pc.name, 'terminal', `c${key}`])}>Open in {words.terminal}</Button>
        )}
        {dead ? actions.has('claude.clear') && <Button disabled={off} onClick={() => clear(key)}>Clear</Button>
          : actions.has('claude.stop') && <Button kind="danger" disabled={off} onClick={() => act('claude.stop', { key }, { vars: { name: label } })}>Stop</Button>}
      </div>
      <Output text={tail} />
    </>
  );
}
