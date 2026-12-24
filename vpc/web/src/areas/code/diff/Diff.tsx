import { goToNextChunk, goToPreviousChunk, MergeView } from '@codemirror/merge';
import { EditorState, Text, type Extension } from '@codemirror/state';
import { EditorView, highlightSpecialChars, lineNumbers } from '@codemirror/view';
import { IconChevronDown, IconChevronUp, IconX } from '@tabler/icons-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Button, Empty, ErrorState, Loading, Segmented, useAct, useSystem, type VpcError } from '../../../core/index.ts';
import { look } from '../editor/look.ts';
import { languageOf, loadLanguage } from '../lib/languages.ts';
import { take } from '../lib/shape.ts';
import type { Compared, Work } from '../types/page.ts';
import { asError } from '../work/error.ts';
import css from './diff.module.css';
import { DIFF, FOLDED, inOneColumn } from './twoVersions.ts';

type Texts = { old: string | null; new: string | null; from?: string };
const EMPTY = Text.of(['']);

/** Two texts in one column on a phone and in two on a computer. A tap on a line of the present one opens the file there. */
function draw(host: HTMLElement, [old, now]: [Text, Text], { columns, language, onLine }: { columns: boolean; language: Extension; onLine: (line: number) => void }): { view: EditorView; end: () => void } {
  const common = [lineNumbers(), highlightSpecialChars(), look, language, EditorState.readOnly.of(true), EditorView.editable.of(false)];
  const opens = EditorView.domEventHandlers({
    click: (event, view) => {
      if (!view.state.selection.main.empty || (event.target as Element).closest('.cm-collapsedLines, .cm-deletedChunk')) return false;
      const at = view.posAtCoords({ x: event.clientX, y: event.clientY });
      if (at !== null) onLine(view.state.doc.lineAt(at).number);
      return false;
    },
  });
  if (columns) {
    const both = new MergeView({ parent: host, a: { doc: old, extensions: common }, b: { doc: now, extensions: [common, opens] }, collapseUnchanged: FOLDED, diffConfig: DIFF });
    return { view: both.b, end: () => both.destroy() };
  }
  const view = new EditorView({ parent: host, state: EditorState.create({ doc: now, extensions: [common, opens, EditorView.lineWrapping, inOneColumn(old)] }) });
  return { view, end: () => view.destroy() };
}

/** What changed in a file since the last commit, or against what is staged. It stands in the place of the text until he closes it. */
export function Diff({ work, compared, columns, onClose }: { work: Work; compared: Compared; columns: boolean; onClose: () => void }) {
  const act = useAct();
  const { path: paths } = useSystem();
  const { path, base } = compared;
  const { git, project, open } = work;
  const [texts, setTexts] = useState<Texts | null>(null);
  const [error, setError] = useState<VpcError | null>(null);
  const host = useRef<HTMLDivElement>(null);
  const shown = useRef<EditorView | null>(null);
  const name = paths.name(path);
  const row = git?.root ? git.rows.find((one) => paths.join(git.root, one.path) === path) : undefined;
  const staged = Boolean(row && row.index !== '.' && row.index !== 'U');
  const told = `${row ? `${row.index}${row.work}` : ''} ${work.desk.find(path)?.base ?? ''}`;          // changes again and again while he looks at it

  const read = useCallback(async () => {
    try { setTexts(await act('code.diff', { path, base }, { quiet: true })); setError(null); } catch (failed) { setError(asError(failed)); }
  }, [act, path, base]);
  useEffect(() => { setTexts(null); setError(null); }, [path, base]);
  useEffect(() => { void read(); }, [read, told]);

  const [old, now] = texts ? [texts.old === null ? EMPTY : take(texts.old).doc, texts.new === null ? EMPTY : take(texts.new).doc] : [EMPTY, EMPTY];
  const same = Boolean(texts && texts.old !== null && texts.new !== null && old.eq(now));
  useEffect(() => {
    if (!texts || same || !host.current) return undefined;
    let ends = () => {};
    let gone = false;
    void loadLanguage(languageOf(name, now.line(1).text)).then((support) => {
      if (gone || !host.current) return;
      const drawn = draw(host.current, [old, now], { columns, language: support ?? [], onLine: (line) => { if (texts.new !== null) { onClose(); open(path, { line }); } } });
      shown.current = drawn.view;
      ends = drawn.end;
    });
    return () => { gone = true; shown.current = null; ends(); };
  }, [texts, same, columns]);

  const step = (command: typeof goToNextChunk) => () => { if (shown.current) command(shown.current); };
  const says = texts?.old === null ? 'A new file' : texts?.new === null ? 'It is deleted' : texts?.from ? `Its name was ${texts.from}` : '';
  const reason = error?.extra.reason;
  return (
    <section className={css.diff} aria-label={`What changed in ${name}`}>
      <header className={css.head}>
        <h2 data-cut title={path}>{name}<small>{says}</small></h2>
        {staged && <Segmented<Compared['base']> label="Compared with" value={base} options={[{ v: 'head', label: 'Last commit' }, { v: 'index', label: 'Staged' }]} onChange={(next) => work.setDiff({ path, base: next })} />}
        <Button kind="plain" icon={IconChevronUp} label="Previous change" disabled={!texts || same} onClick={step(goToPreviousChunk)} />
        <Button kind="plain" icon={IconChevronDown} label="Next change" disabled={!texts || same} onClick={step(goToNextChunk)} />
        <Button kind="plain" icon={IconX} label="Close" onClick={onClose} />
      </header>
      {error && !texts ? (reason === 'large' || reason === 'binary' ? <Empty text={reason === 'large' ? `${name} is too large to compare here.` : `${name} is no text.`} /> : <ErrorState error={error} onRetry={() => void read()} />)
        : !texts ? <Loading shape="block" /> : same ? <Empty text={`Nothing in ${project?.name ?? 'the project'} differs here: ${name} is as it was.`} action={<Button onClick={() => { onClose(); open(path); }}>Open the file</Button>} />
          : <div ref={host} className={css.both} data-sideways data-cut data-columns={columns || undefined} tabIndex={0} role="region" aria-label={`${name}, ${base === 'head' ? 'the last commit' : 'what is staged'} and now`} />}
    </section>
  );
}
