import { IconPlayerStop, IconSearch } from '@tabler/icons-react';
import { useMemo } from 'react';
import { Button, Empty, Loading, useSystem } from '../../../core/index.ts';
import type { Project } from '../types/code.ts';
import type { Work } from '../types/page.ts';
import { linesOf, pieces } from './hits.ts';
import { Lines } from './Lines.tsx';
import rows_ from './lines.module.css';
import css from './project.module.css';
import { useSearch } from './useSearch.ts';
import { FileName } from '../../../core/kit/FileName.tsx';

const SWITCHES: { key: 'case' | 'word' | 'regex'; sign: string; label: string }[] = [
  { key: 'case', sign: 'Aa', label: 'Capital letters count' }, { key: 'word', sign: 'ab|', label: 'Whole words' }, { key: 'regex', sign: '.*', label: 'Regular expression' },
];
const FIELD = { autoComplete: 'off', autoCapitalize: 'off', autoCorrect: 'off', spellCheck: false } as const;

/** Looks through every file of the project that git does not ignore. The places come while it looks; one tap opens one, and the list stays. */
export function SearchPart({ work, project, onOpened }: { work: Work; project: Project; onOpened: () => void }) {
  const { path } = useSystem();
  const search = useSearch(work.desk, project.root);
  const { query, asked, rows, running, says, error } = search;
  const lines = useMemo(() => linesOf(rows), [rows]);
  const files = lines.length - rows.length;
  return (
    <div className={css.part}>
      <form className={css.query} role="search" onSubmit={(event) => { event.preventDefault(); search.start(); }}>
        {/* On a phone the keyboard would lie over the places that he comes back for. */}
        <input {...FIELD} data-autofocus={!work.touch || !rows.length || undefined} autoFocus={!work.touch} className={css.field} value={query.q} maxLength={200} placeholder={`Search in ${project.name}`} aria-label={`Search in ${project.name}`} enterKeyHint="search"
          onChange={({ target }) => search.change({ q: target.value })} />
        <input {...FIELD} className={css.field} value={query.only} placeholder="Only in, like *.ts, src/" aria-label="Only in these files" onChange={({ target }) => search.change({ only: target.value })} />
        <div className={css.choices}>
          <div className={css.switches} role="group" aria-label="How to look">
            {SWITCHES.map(({ key, sign, label }) => (
              <button key={key} type="button" title={label} aria-label={label} aria-pressed={query[key]} onClick={() => (query.q && asked.q ? search.start({ [key]: !query[key] }) : search.change({ [key]: !query[key] }))}>{sign}</button>
            ))}
          </div>
          {running ? <Button icon={IconPlayerStop} label="Stop" onClick={search.stop} /> : <Button submit kind="primary" icon={IconSearch} label="Search" disabled={!query.q} />}
        </div>
      </form>
      <p className={css.says} role="status">
        {error ? <span className={css.wrong}>{error}</span> : rows.length ? `${rows.length.toLocaleString('en-GB')} ${rows.length === 1 ? 'line' : 'lines'} in ${files} ${files === 1 ? 'file' : 'files'}${running ? ' so far' : ''}${/More than|Stopped/.test(says) ? `. ${says}` : ''}` : ''}
      </p>
      {lines.length > 0 ? (
        <Lines items={lines} role="listbox" label="Found places" start={search.top.px} onScroll={(px) => { search.top.px = px; }} keyOf={(line, i) => (line.kind === 'file' ? line.path : `${line.hit.path}:${line.hit.line}:${i}`)}
          onOpen={(line) => {
            const file = path.join(project.root, line.kind === 'file' ? line.path : line.hit.path);
            work.open(file, line.kind === 'hit' ? { line: line.hit.line, col: line.hit.col, len: line.hit.len } : undefined);
            onOpened();
          }}
          render={(line) => {
            if (line.kind === 'file') return <div className={rows_.file}><span className={rows_.name} data-cut><b><FileName name={path.name(line.path)} /></b> <small>{path.folder(line.path)}</small></span><span className={rows_.count}>{line.count}</span></div>;
            const [before, place, after] = pieces(line.hit);
            return <div className={rows_.hit}><span className={rows_.count}>{line.hit.line}</span><span className={rows_.code} data-cut>{before}<mark>{place}</mark>{after}</span></div>;
          }} />
      ) : running ? <Loading count={6} /> : says && !error ? <Empty text={<span className={css.long}>{says.startsWith('Stopped') ? `${says} before anything was found.` : `"${asked.q}" is in no file${asked.only.trim() ? ' there' : ''}. ${says}.`}</span>} /> : null}
    </div>
  );
}
