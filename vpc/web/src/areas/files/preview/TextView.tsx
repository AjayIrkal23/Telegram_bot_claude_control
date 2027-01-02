import { IconChevronDown, IconChevronUp } from '@tabler/icons-react';
import { useDeferredValue, useEffect, useMemo, useRef, useState, type CSSProperties } from 'react';
import { Button, formatBytes, SearchField, Segmented, type VpcError } from '../../../core/index.ts';
import { utf8 } from '../../../core/lib/bytes.ts';
import { Lines, type LinesHandle } from '../../terminal/history/Lines.tsx';
import { find } from '../../terminal/history/search.ts';
import { useFilesAct } from '../hooks/useFiles.ts';
import { one } from '../lib/refs.ts';
import type { Item, Piece } from '../types/files.ts';
import css from './preview.module.css';

/** Bytes that the PC gives at once, at most. */
export const PIECE = 262_144;
const NO_MARKS: ReadonlySet<number> = new Set();
type Part = 'start' | 'end';

/** A text file to read, from its beginning or its end, piece by piece, with a search in what is there. Changing it is the editor's (package P20). */
export function TextView({ item, root, first }: { item: Item; root: boolean; first: Piece }) {
  const run = useFilesAct(root);
  const [from, setFrom] = useState<Part>('start');               // what he asked for; `of` is what stands here
  const [{ of, text }, setShown] = useState<{ of: Part; text: string }>({ of: 'start', text: first.text ?? '' });
  const round = useRef(0);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [at, setAt] = useState(0);
  const list = useRef<LinesHandle>(null);
  const long = first.size > PIECE;
  // The PC cuts no letter in two: what it gave ends with a whole one, so the next piece begins right after it.
  const read = useMemo(() => utf8(text).length, [text]);
  const lines = useMemo(() => text.replaceAll('\r\n', '\n').split('\n'), [text]);
  const wanted = useDeferredValue(query);
  const found = useMemo(() => find(lines, wanted, false), [lines, wanted]);

  const ask = async (args: { offset: number; tail: boolean }, put: (piece: Piece) => void) => {
    round.current += 1;
    const mine = round.current;
    const wrong = (why: string) => { setError(why); setFrom('start'); };       // the beginning goes on standing here
    try {
      const piece: Piece = await run('read', { ...one('path', item.ref), limit: PIECE, ...args }, { quiet: true });
      if (mine !== round.current) return;                                      // he has asked for another part since
      if (piece.binary) wrong('What follows is no text.'); else { setError(''); put(piece); }
    } catch (failed) { if (mine === round.current) wrong((failed as VpcError).msg); }
  };
  const more = () => ask({ offset: read, tail: false }, (piece) => setShown({ of: 'start', text: text + piece.text }));
  const change = async (next: Part) => {
    setFrom(next);
    if (next === 'start') { round.current += 1; setError(''); setShown({ of: 'start', text: first.text ?? '' }); return; }
    await ask({ offset: 0, tail: true }, (piece) => { setShown({ of: 'end', text: piece.text! }); requestAnimationFrame(() => list.current?.end()); });
  };
  const show = (index: number) => {
    if (!found.length) return;
    const next = (index + found.length) % found.length;
    setAt(next);
    list.current?.show(found[next].line, found[next].from, found[next].to);
  };
  useEffect(() => { if (found.length) show(0); }, [found]);
  return (
    <div className={css.text}>
      <div className={css.tools}>
        <SearchField value={query} onChange={setQuery} onSubmit={() => show(at + 1)} placeholder="Find in this text" />
        {query && (
          <span className={css.steps}>
            <output>{found.length ? `${at + 1} of ${found.length}` : 'Nothing'}</output>
            <Button kind="plain" icon={IconChevronUp} label="Previous place" disabled={!found.length} onClick={() => show(at - 1)} />
            <Button kind="plain" icon={IconChevronDown} label="Next place" disabled={!found.length} onClick={() => show(at + 1)} />
          </span>
        )}
      </div>
      <div className={css.lines} style={{ '--rows': lines.length } as CSSProperties}><Lines ref={list} lines={lines} found={found} now={found[at] ?? null} prompts={NO_MARKS} label={`Text of ${item.name}`} onPlace={() => {}} /></div>
      {long && (
        <div className={css.pages}>
          <Segmented label="Part of the file" value={from} options={[{ v: 'start', label: 'Start' }, { v: 'end', label: 'End' }]} onChange={(next) => void change(next)} />
          {from === 'start' && read < first.size && <Button onClick={more}>{`Read on, ${formatBytes(first.size - read)} left`}</Button>}
          {of === 'end' && <span className={css.note}>{`The last ${formatBytes(read)} of ${formatBytes(first.size)}`}</span>}
        </div>
      )}
      {error && <p role="alert" className={css.note}>{error}</p>}
    </div>
  );
}
