import { IconLayoutColumns, IconLayoutRows, IconPlus, IconX } from '@tabler/icons-react';
import { useEffect, useRef, useState } from 'react';
import { Button, Empty, Loading, useSystem } from '../../../core/index.ts';
import { Unread } from '../../overview/Unread.tsx';
import type { OwnKey } from '../../terminal/input/own.ts';
import { TerminalPane } from '../../terminal/pane.tsx';
import bars from '../frame/bars.module.css';
import type { Place, Project } from '../types/code.ts';
import css from './beside.module.css';
import type { Terminals } from './useTerminals.ts';

/**
 * The terminal of the project beside its texts. Every one that he has looked at stays connected behind the one in front, so that a change of the file or of the tab takes
 * nothing away from it. `way` null: a phone, where it stands alone. `onWay` null: no room to have it at the right. `lying`: a phone on its side, where the terminal lies
 * over every other button, so that its own bar has the way back to the text.
 */
export function Beside({ pc, project, terminals, shown, focused, way, lying, onWay, onClose, onPath }: {
  pc: string; project: Project; terminals: Terminals; shown: boolean; focused: boolean; way: 'below' | 'beside' | null; lying: boolean;
  onWay: (() => void) | null; onClose: () => void; onPath: (path: string, place?: Place) => void;
}) {
  const { terminal } = useSystem();
  const { list, error, again, now, choose, make, making, gone } = terminals;
  const [met, setMet] = useState<ReadonlySet<string>>(new Set());
  const asked = useRef('');
  const open = async () => { try { await make(); } catch { /* the core has said why */ } };
  // He wants a terminal: when none stands in this project there is no list to look at first. "Terminal here" brings its own.
  useEffect(() => {
    if (!shown || !list || asked.current === project.root) return;
    asked.current = project.root;
    if (!list.length && !making) void open();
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
        <Button kind="plain" icon={IconPlus} label={`New ${terminal} in ${project.name}`} busy={making} onClick={open} />
        {way && onWay && <Button kind="plain" icon={way === 'below' ? IconLayoutColumns : IconLayoutRows} label={way === 'below' ? 'Put it at the right' : 'Put it below'} onClick={onWay} />}
        {way && <Button kind="plain" icon={IconX} label={`Hide the ${terminal}`} onClick={onClose} />}
      </div>
      {/* A card of the kit: its empty state takes less room than that of a page. */}
      <div className={css.shell} data-card>
        {list?.filter(({ id }) => id === now || met.has(id)).map(({ id }) => (
          <TerminalPane key={id} pc={pc} id={id} root={false} hidden={!shown || id !== now} focused={focused} onBack={lying ? onClose : undefined} onGone={() => gone(id)} onOwnKey={own}
            onPath={(path, line, column) => onPath(path, line ? { line, col: Math.max(0, (column ?? 1) - 1) } : undefined)} />
        ))}
        {!list ? <Unread error={error} again={again} shape="block" /> : making ? <Loading shape="block" /> : !list.length && <Empty text={`No ${terminal} in ${project.name}.`} action={<Button kind="primary" onClick={open}>Open one</Button>} />}
      </div>
    </section>
  );
}
