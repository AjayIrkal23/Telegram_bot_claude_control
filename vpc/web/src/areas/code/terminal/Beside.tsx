import { IconLayoutColumns, IconLayoutRows, IconPlus, IconX } from '@tabler/icons-react';
import { useEffect, useRef, useState } from 'react';
import { Button, Empty, Loading, useSystem } from '../../../core/index.ts';
import type { OwnKey } from '../../terminal/input/own.ts';
import { TerminalPane } from '../../terminal/pane.tsx';
import bars from '../frame/bars.module.css';
import type { Place, Project } from '../types/code.ts';
import css from './beside.module.css';
import type { Terminals } from './useTerminals.ts';

/**
 * The terminal of the project beside its texts. Every one that he has looked at stays connected behind the one in front, so that a change of the file or of the tab takes
 * nothing away from it. `way` null: a phone, where it stands alone.
 */
export function Beside({ pc, project, terminals, shown, focused, way, onWay, onClose, onPath }: {
  pc: string; project: Project; terminals: Terminals; shown: boolean; focused: boolean; way: 'below' | 'beside' | null;
  onWay: () => void; onClose: () => void; onPath: (path: string, place?: Place) => void;
}) {
  const { terminal } = useSystem();
  const { list, now, choose, make, gone } = terminals;
  const [met, setMet] = useState<ReadonlySet<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const asked = useRef('');
  const open = async () => { setBusy(true); try { await make(); } catch { /* the core has said why */ } finally { setBusy(false); } };
  // He wants a terminal: when none stands in this project there is no list to look at first.
  useEffect(() => {
    if (!shown || !list || asked.current === project.root) return;
    asked.current = project.root;
    if (!list.length) void open();
  }, [shown, list, project.root]);
  useEffect(() => { if (shown && now) setMet((old) => (old.has(now) ? old : new Set(old).add(now))); }, [shown, now]);
  const own = (key: OwnKey) => {
    if (key === 'editor') onClose();
    else if ((key === 'next' || key === 'previous') && list?.length && now) choose(list[(list.findIndex(({ id }) => id === now) + (key === 'next' ? 1 : -1) + list.length) % list.length].id);
  };
  return (
    <section className={css.shells} aria-label={`${terminal} of ${project.name}`}>
      <div className={css.row}>
        <div className={bars.tabs} role="tablist" aria-label={`Open in ${project.name}`} data-sideways>
          {list?.map(({ id, title }) => <button key={id} type="button" role="tab" aria-selected={id === now} onClick={() => choose(id)}><span className={bars.label} data-cut>{title}</span></button>)}
        </div>
        <Button kind="plain" icon={IconPlus} label={`New ${terminal} in ${project.name}`} busy={busy} onClick={open} />
        {way && <Button kind="plain" icon={way === 'below' ? IconLayoutColumns : IconLayoutRows} label={way === 'below' ? 'Put it at the right' : 'Put it below'} onClick={onWay} />}
        {way && <Button kind="plain" icon={IconX} label={`Hide the ${terminal}`} onClick={onClose} />}
      </div>
      <div className={css.shell}>
        {list?.filter(({ id }) => id === now || met.has(id)).map(({ id }) => (
          <TerminalPane key={id} pc={pc} id={id} root={false} hidden={!shown || id !== now} focused={focused} onGone={() => gone(id)} onOwnKey={own}
            onPath={(path, line, column) => onPath(path, line ? { line, col: Math.max(0, (column ?? 1) - 1) } : undefined)} />
        ))}
        {!list || busy ? <Loading shape="block" /> : !list.length && <Empty text={`No ${terminal} in ${project.name}.`} action={<Button kind="primary" onClick={open}>Open one</Button>} />}
      </div>
    </section>
  );
}
