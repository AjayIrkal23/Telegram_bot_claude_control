import { IconChevronDown, IconChevronRight, IconDots } from '@tabler/icons-react';
import { useEffect } from 'react';
import { Empty, ErrorState, Loading, toast } from '../../../core/index.ts';
import type { Project } from '../types/code.ts';
import type { Work } from '../types/page.ts';
import { Lines } from './Lines.tsx';
import rows_ from './lines.module.css';
import css from './project.module.css';
import { saysOf, type Row } from './tree.ts';
import { useTree } from './useTree.ts';
import { FileName } from '../../../core/kit/FileName.tsx';

/** The folder of the project. A tap opens; what else can be done with an entry stands behind its dots, or the right button of the mouse. */
export function Tree({ work, project, onOpened }: { work: Work; project: Project; onOpened: () => void }) {
  const { desk, git, ask } = work;
  const { rows, error, toggle, again, kept, reveal, cut } = useTree(desk, project.root, git);
  const current = desk.current && !desk.current.root ? desk.current.path : null;
  useEffect(() => { if (current) reveal(current); }, [current, reveal]);
  const open = async ({ item, open: isOpen }: Row) => {
    if (isOpen !== undefined) { toggle(item.path); return; }
    if (item.b) { toast('The name of this file is no text. Open it in Files.', 'warn', desk.pc); return; }
    if (item.type === 'link' && await desk.leads(item.path) === 'folder') { toggle(item.path, true); return; }
    work.open(item.path);
    onOpened();
  };
  const chosen = rows.findIndex(({ item }) => item.path === current);
  const waits = !rows.length && !error && !kept.folders.get(project.root);
  return (
    <div className={css.part}>
      {error ? <ErrorState error={error} onRetry={again} /> : waits ? <Loading count={8} /> : !rows.length ? <Empty text={`${project.name} is empty.`} /> : (
        <Lines key={project.root} items={rows} role="tree" label={`Files of ${project.name}`} chosen={chosen} keyOf={({ item }) => item.path} onOpen={(row) => void open(row)} start={kept.top} onScroll={(top) => { kept.top = top; }}
          state={({ item, deep, open: isOpen, mark }) => ({ level: deep + 1, expanded: isOpen, says: saysOf(mark) ? `${item.name}, ${saysOf(mark)}` : item.name })}
          onKey={({ key }, { item, open: isOpen }) => {
            if (key === 'ArrowRight' && isOpen === false) toggle(item.path, true);
            else if (key === 'ArrowLeft' && isOpen) toggle(item.path, false);
            else if (key === 'ContextMenu' || key === 'F2' || key === 'Delete') ask({ kind: 'entry', entry: item });
            else return false;
            return true;
          }}
          render={({ item, deep, open: isOpen, mark, pale }) => (
            <div className={rows_.entry} data-pale={pale || undefined} data-mark={mark || undefined} style={{ '--deep': deep } as React.CSSProperties}
              onContextMenu={(event) => { event.preventDefault(); ask({ kind: 'entry', entry: item }); }}>
              <span className={rows_.turn} aria-hidden="true">{isOpen === undefined ? null : isOpen ? <IconChevronDown size={16} stroke={1.8} /> : <IconChevronRight size={16} stroke={1.8} />}</span>
              <span className={rows_.name} data-cut><FileName name={item.name} /></span>
              {mark && <span className={rows_.mark} aria-hidden="true">{mark}</span>}
              <span role="presentation" className={rows_.dots} onClick={(event) => { event.stopPropagation(); ask({ kind: 'entry', entry: item }); }}><IconDots size={18} stroke={1.8} aria-hidden="true" /></span>
            </div>
          )} />
      )}
      {cut && <p className={css.says}>A folder here has more than 5,000 entries. Find file reaches the others.</p>}
    </div>
  );
}
