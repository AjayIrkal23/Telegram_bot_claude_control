import { Empty, Loading, useSystem } from '../../../core/index.ts';
import type { GitRow, Project, Repository } from '../types/code.ts';
import type { Compared, Work } from '../types/page.ts';
import { Lines } from './Lines.tsx';
import rows_ from './lines.module.css';
import css from './project.module.css';
import { saysOf } from './tree.ts';
import { FileName } from '../../../core/kit/FileName.tsx';

type Line = { kind: 'title'; text: string } | { kind: 'row'; row: GitRow; base: Compared['base'] };

/** What is staged and what is not stand apart, as git has them; a file can be in both. */
export function linesOf({ rows }: Repository): Line[] {
  const half = rows.filter(({ index }) => index === 'U');
  const staged = rows.filter(({ index }) => index !== '.' && index !== 'U');
  const open = rows.filter(({ work, index }) => work !== '.' && index !== 'U');
  const part = (text: string, list: GitRow[], base: Compared['base']): Line[] => (list.length ? [{ kind: 'title', text }, ...list.map((row): Line => ({ kind: 'row', row, base }))] : []);
  return [...part('In conflict', half, 'head'), ...part(staged.length ? 'Not staged' : 'Changed', open, staged.length ? 'index' : 'head'), ...part('Staged', staged, 'head')];
}

/** Only looking: what is committed and pushed he does in the terminal, or lets Claude do it. */
export function Changes({ work, project, onOpened }: { work: Work; project: Project; onOpened: () => void }) {
  const { path } = useSystem();
  const { git, desk } = work;
  if (!git) return <Loading count={5} />;
  if (git.root === null) return <Empty text={git.why === 'not_yours' ? 'git does not read this folder, because it belongs to somebody else.' : `git cannot read this folder on ${desk.pc}.`} />;
  const lines = linesOf(git);
  return (
    <div className={css.part}>
      <p className={css.says} role="status">{`${git.detached ? `At commit ${git.branch}, on no branch` : git.branch}${git.state ? `, ${git.state}` : ''}${git.ahead ? `, ${git.ahead} ahead` : ''}${git.behind ? `, ${git.behind} behind` : ''}`}</p>
      {!lines.length ? <Empty text="Everything is committed." /> : (
        <Lines items={lines} role="listbox" label={`Changes in ${project.name}`} keyOf={(line) => (line.kind === 'title' ? line.text : `${line.base} ${line.row.index}${line.row.work} ${line.row.path}`)}
          heading={(line) => line.kind === 'title'}
          state={(line) => (line.kind === 'row' ?{ says: `${line.row.from ? `${line.row.from} → ` : ''}${line.row.path}, ${saysOf(line.base === 'index' || line.row.index === '.' ? line.row.work : line.row.index)}` } : {})}
          onOpen={(line) => {
            if (line.kind === 'title') return;
            const full = path.join(project.root, line.row.path);
            if (line.row.path.endsWith('/')) { work.setView('files'); return; }                // a new folder: git names nothing inside
            if (line.row.work === '?') work.open(full); else work.setDiff({ path: full, base: line.base });
            onOpened();
          }}
          render={(line) => (line.kind === 'title' ? <div className={rows_.title}>{line.text}</div> : (
            <div className={rows_.file} data-mark={line.base === 'index' || line.row.index === '.' ? line.row.work : line.row.index}>
              <span className={rows_.name} data-cut><b><FileName name={path.name(line.row.path.replace(/\/$/, ''))} /></b> <small>{path.folder(line.row.path.replace(/\/$/, ''))}</small></span>
              <span className={rows_.mark} aria-hidden="true">{line.base === 'index' || line.row.index === '.' ? line.row.work : line.row.index}</span>
            </div>
          ))} />
      )}
      {git.more && <p className={css.says}>More than 2,000. The rest stands in the terminal: git status</p>}
    </div>
  );
}
