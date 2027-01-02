import { IconChevronDown, IconDots, IconFileSearch } from '@tabler/icons-react';
import type { ReactNode } from 'react';
import { Button, Segmented } from '../../../core/index.ts';
import type { Project } from '../types/code.ts';
import type { SideView, Work } from '../types/page.ts';
import { Changes } from './Changes.tsx';
import css from './project.module.css';
import { SearchPart } from './SearchPart.tsx';
import { Tree } from './Tree.tsx';

/** Files, search and changes of the project: beside the text on a computer, in a sheet where there is less room. `onOpened` closes that sheet. */
export function Side({ work, project, onOpened }: { work: Work; project: Project; onOpened: () => void }) {
  const { git, view, setView } = work;
  // Without a repository, or without git on the PC, this part is not there at all.
  const hasGit = project.git && !(git?.root === null && (git.why === 'none' || git.why === 'no_git'));
  const now: SideView = view === 'changes' && !hasGit ? 'files' : view;
  const changed = git?.root && git.rows.length ? ` ${git.rows.length}${git.more ? '+' : ''}` : '';
  const options: { v: SideView; label: ReactNode; name?: string }[] = [
    { v: 'files', label: 'Files' }, { v: 'search', label: 'Search' },
    ...(hasGit ? [{ v: 'changes' as const, name: `Changes${changed}`, label: <span className={css.changes}><span data-cut>Changes</span><span className={css.count}>{changed}</span></span> }] : []),
  ];
  return (
    <div className={css.side}>
      <div className={css.project}>
        <button type="button" aria-label={`${project.name}: open another project`} onClick={() => work.ask({ kind: 'projects' })}>
          <b data-cut>{project.name}</b>
          {git?.root && <small data-cut>{git.branch}</small>}
          <IconChevronDown size={16} stroke={2} aria-hidden="true" />
        </button>
        {/* The keyboard has Ctrl P; a finger has this. */}
        <Button kind="plain" icon={IconFileSearch} label={work.touch ? 'Find file' : 'Find file, Ctrl P'} onClick={() => work.ask({ kind: 'names' })} />
        <Button kind="plain" icon={IconDots} label={`More for ${project.name}`} onClick={() => work.ask({ kind: 'entry', entry: { name: project.name, path: project.root, type: 'dir', size: 0 } })} />
      </div>
      <div className={css.views}><Segmented<SideView> label="What to show of the project" value={now} options={options} onChange={setView} /></div>
      {now === 'files' && <Tree work={work} project={project} onOpened={onOpened} />}
      {now === 'search' && <SearchPart work={work} project={project} onOpened={onOpened} />}
      {now === 'changes' && <Changes work={work} project={project} onOpened={onOpened} />}
    </div>
  );
}
