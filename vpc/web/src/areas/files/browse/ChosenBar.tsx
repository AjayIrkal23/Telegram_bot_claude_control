import { IconDots, IconX } from '@tabler/icons-react';
import { Button, useAct, usePc, useSession, useSize } from '../../../core/index.ts';
import { usePane } from '../lib/pane.ts';
import { countOf, many } from '../lib/refs.ts';
import { useOut } from '../transfers/hooks/useOut.ts';
import type { Ask, Item } from '../types/files.ts';
import css from './chosen.module.css';

/** In a narrow list the buttons take more lines, and he moves the edge of the lists: so the list is told how much of its end lies under the bar (`.above`). */
const tell = (bar: HTMLDivElement) => {
  const list = bar.parentElement!;
  const watch = new ResizeObserver(() => list.style.setProperty('--bar', `${bar.offsetHeight}px`));
  watch.observe(bar);
  return () => watch.disconnect();
};

/** What is done most with everything that he has selected, in words. All of it stands under "More". */
export function ChosenBar({ items, root, onAsk, onAll, onNone, onDone, onFail }: {
  items: Item[]; root: boolean; onAsk: (ask: Ask) => void; onAll: () => unknown; onNone: () => void; onDone: () => void; onFail: (error: unknown) => void;
}) {
  const act = useAct();
  const { name } = usePc();
  const wide = useSize() !== 'phone';
  const { actions } = useSession();
  const { peer } = usePane();
  const out = useOut(items, root, onAsk);
  const trash = async () => {
    try { await act('files.trash', many(items.map(({ ref }) => ref)), { vars: { n: countOf(items) } }); onDone(); } catch (failed) { onFail(failed); throw failed; }
  };
  const over = out.over.map(({ pc, go }) => <Button key={pc} kind={wide ? 'primary' : 'soft'} onClick={go}>{`Copy to ${pc}`}</Button>);
  const share = out.share && <Button onClick={out.share}>Share…</Button>;
  return (
    <div ref={tell} className={css.float} role="toolbar" aria-label="Selected files" data-wide={wide || undefined}>
      <output>{`${items.length} selected`}</output>
      <Button kind="plain" onClick={onAll}>All</Button>
      <Button kind="plain" icon={IconX} label="Select nothing" onClick={onNone} />
      <div className={css.does}>
        {wide && over}
        {out.download && <Button onClick={out.download}>Download</Button>}
        {/* On a phone there is room for one of them: another app of it is nearer than the other PC. */}
        {share}
        {!wide && !share && over}
        {wide && !peer && actions.has(root ? 'rfiles.move' : 'files.move') && <Button onClick={() => onAsk({ kind: 'move', items })}>Move to…</Button>}
        {root ? actions.has('rfiles.delete') && <Button kind="danger" onClick={() => onAsk({ kind: 'delete', items })}>{`Delete on ${name}`}</Button> :actions.has('files.trash') && <Button onClick={trash}>Trash</Button>}
        <Button icon={IconDots} label="More" onClick={() => onAsk({ kind: 'item', items })} />
      </div>
    </div>
  );
}
