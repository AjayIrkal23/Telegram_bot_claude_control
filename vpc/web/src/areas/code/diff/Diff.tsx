import { goToNextChunk, goToPreviousChunk } from '@codemirror/merge';
import { IconChevronDown, IconChevronUp, IconX } from '@tabler/icons-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Button, Empty, ErrorState, Loading, Segmented, useAct, useSystem, useTopic, type VpcError } from '../../../core/index.ts';
import { languageOf, loadLanguage } from '../lib/languages.ts';
import { take } from '../lib/shape.ts';
import type { FileRow } from '../types/code.ts';
import type { Compared, Work } from '../types/page.ts';
import { asError } from '../work/error.ts';
import css from './diff.module.css';
import { draw, type Drawn, type Place } from './draw.ts';
import { besidesLines } from './twoVersions.ts';

type Texts = { old: string | null; new: string | null; from?: string };

/** What changed in a file since the last commit, or against what is staged. It stands in the place of the text until he closes it. */
export function Diff({ work, compared, columns, onClose }: { work: Work; compared: Compared; columns: boolean; onClose: () => void }) {
  const act = useAct();
  const { path: paths } = useSystem();
  const { path, base } = compared;
  const { git, open } = work;
  const [texts, setTexts] = useState<Texts | null>(null);
  const [error, setError] = useState<VpcError | null>(null);
  const host = useRef<HTMLDivElement>(null);
  const shown = useRef<Drawn | null>(null);
  const name = paths.name(path);
  const row = useMemo(() => {
    // git writes "/" on Windows too, and there a file of the tree has the other slash.
    const whole = (one: string) => paths.parts(one).at(-1)?.path;
    return git?.root ? git.rows.find((one) => whole(paths.join(git.root, one.path)) === whole(path)) : undefined;
  }, [git, path, paths]);
  const staged = Boolean(row && row.index !== '.' && row.index !== 'U');
  // git's letters stay as they are when a changed file is written once more, and the file need not be open in a tab: so it is watched by itself.
  const watched = useTopic<{ rows: FileRow[] }>('code_files', { paths: [path] }).data?.rows.find((one) => one.path === path);
  const written = watched && (watched.gone ? 'gone' : watched.sha256);
  const told = `${row ? `${row.index}${row.work}` : ''} ${work.desk.find(path)?.base ?? ''} ${written ?? ''}`;          // changes again and again while he looks at it
  const asked = useRef(0);
  const place = useRef<Place | null>(null);

  const read = useCallback(async () => {
    const mine = (asked.current += 1);
    try {
      const next: Texts = await act('code.diff', { path, base }, { quiet: true });
      if (mine !== asked.current) return;                              // a later question is on its way, and this answer may be the older one
      // The same texts keep what is drawn, with the place where he reads.
      setTexts((drawn) => (drawn && drawn.old === next.old && drawn.new === next.new && drawn.from === next.from ? drawn : next));
      setError(null);
    } catch (failed) {
      if (mine !== asked.current) return;
      const found = asError(failed);
      // What is drawn is then not the file any more; anything else may pass, and the last texts stay.
      if (found.extra.reason === 'large' || found.extra.reason === 'binary') setTexts(null);
      setError(found);
    }
  }, [act, path, base]);
  useEffect(() => { setTexts(null); setError(null); }, [path, base]);
  useEffect(() => { void read(); }, [read, told]);

  // Once for each answer: the page is drawn anew with every word of the PC, and two texts may have 2 MB each.
  const { old, now, same, besides } = useMemo(() => {
    const [was, is] = [take(texts?.old ?? ''), take(texts?.new ?? '')];
    return { old: was.doc, now: is.doc, same: Boolean(texts) && was.doc.eq(is.doc), besides: besidesLines(was.shape, is.shape, Boolean(texts?.from)) };
  }, [texts]);
  useEffect(() => {
    if (!texts || same || !host.current) return undefined;
    let gone = false;
    void loadLanguage(languageOf(name, (now.length ? now : old).line(1).text)).then((support) => {
      if (gone || !host.current) return;
      shown.current = draw(host.current, [old, now], {
        columns, language: support ?? [], place: place.current, onLine: (line) => { if (texts.new !== null) { onClose(); open(path, { line }); } },
      });
    });
    return () => {
      gone = true;
      if (!shown.current) return;
      place.current = shown.current.place();
      shown.current.end();
      shown.current = null;
    };
  }, [texts, same, columns]);

  const step = (command: typeof goToNextChunk) => () => { if (shown.current) command(shown.current.view); };
  const { old: before, new: here, from } = texts ?? { old: null, new: null };
  const nowhere = before === null && here === null;
  const says = nowhere ? '' : before === null ? 'A new file' : here === null ? 'It is deleted' : from ? `Its name was ${from}` : '';
  const nothing = nowhere ? `${name} is neither on ${work.desk.pc} nor ${base === 'head' ? 'in the last commit' : 'among what is staged'}.`
    : before === null ? `${name} is empty.` : here === null ? `${name} was empty.`
      : besides ? `${name} differs only in ${besides}.` : `${name} is the same as ${base === 'head' ? 'in the last commit' : 'what is staged'}.`;
  const oneSided = !old.length || !now.length;                         // then all of it is one change, and there is nothing to step to
  const reason = error?.extra.reason;
  return (
    <section className={css.diff} aria-label={`What changed in ${name}`}>
      <header className={css.head}>
        <h2 data-cut title={path}>{name}<small>{says}</small></h2>
        <div className={css.tools}>
          {staged && <Segmented<Compared['base']> label="Compared with" value={base} options={[{ v: 'head', label: 'Last commit' }, { v: 'index', label: 'Staged' }]} onChange={(next) => work.setDiff({ path, base: next })} />}
          {!same && !oneSided && (
            <>
              <Button kind="plain" icon={IconChevronUp} label="Previous change" onClick={step(goToPreviousChunk)} />
              <Button kind="plain" icon={IconChevronDown} label="Next change" onClick={step(goToNextChunk)} />
            </>
          )}
          <Button kind="plain" icon={IconX} label="Close" onClick={onClose} />
        </div>
      </header>
      {error && !texts ? (reason === 'large' || reason === 'binary' ? <Empty text={reason === 'large' ? `${name} is too large to compare here.` : `${name} is no text.`} /> : <ErrorState error={error} onRetry={() => void read()} />)
        : !texts ? <Loading shape="block" />
          : same ? <Empty text={nothing} action={here === null ? undefined : <Button onClick={() => { onClose(); open(path); }}>Open the file</Button>} />
            : <div ref={host} className={css.both} data-sideways data-cut data-columns={columns || undefined} tabIndex={0} role="region" aria-label={`${name}, ${base === 'head' ? 'the last commit' : 'what is staged'} and now`} />}
    </section>
  );
}
