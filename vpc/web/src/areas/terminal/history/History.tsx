import { IconArrowBarToDown, IconChevronDown, IconChevronUp, IconLetterCase, IconSearch, IconX } from '@tabler/icons-react';
import { useDeferredValue, useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react';
import { Button, ErrorState, Loading, useAct, useBackButton, useSession, VpcError } from '../../../core/index.ts';
import { copyText } from '../lib/copy.ts';
import type { TermState } from '../types/term.ts';
import { Lines, type LinesHandle } from './Lines.tsx';
import css from './history.module.css';
import { find, prompts, SHELLS } from './search.ts';

const SOME = 1000;                      // lines that open at once; the rest comes when he looks for it
const ALL = 10_000;
const TURNED = 40;                      // a wheel at the end: he wants to go on working

export type HistoryProps = {
  id: string; root: boolean; title: string; state: TermState | null;
  /** Opened to look for something: the field has the focus. */
  finding: boolean; onClose: () => void;
};

/** What has scrolled away, as text: to read, to mark, to look through, and to go from command to command. */
export function History({ id, root, title, state, finding, onClose }: HistoryProps) {
  const act = useAct();
  const { unlocked } = useSession();
  const [text, setText] = useState<string | null>(null);
  const [error, setError] = useState<VpcError | null>(null);
  const [whole, setWhole] = useState(finding);
  const [query, setQuery] = useState('');
  const [exact, setExact] = useState(false);
  const [at, setAt] = useState(-1);
  const [place, setPlace] = useState<'start' | 'end' | 'between'>('end');
  const list = useRef<LinesHandle>(null);
  const field = useRef<HTMLInputElement>(null);
  const [round, setRound] = useState(0);
  useBackButton(onClose);

  useEffect(() => {
    let over = false;
    if (!unlocked) setText(null);        // it does not wait behind the message for [Copy all]
    const lines = whole ? ALL : SOME;
    act(root ? 'term.root.history' : 'term.history', { id, lines }, { quiet: true })
      .then(({ text: found }) => { if (!over) { setText(found); setError(null); } }, (failed) => { if (!over) setError(failed as VpcError); });
    return () => { over = true; };
  }, [act, id, root, whole, round, unlocked]);

  const lines = useMemo(() => (text ?? '').split('\n'), [text]);
  const wanted = useDeferredValue(query);
  const found = useMemo(() => find(lines, wanted, exact), [lines, wanted, exact]);
  const commands = useMemo(() => (state && SHELLS.has(state.command) ? prompts(lines) : []), [lines, state]);
  const marks = useMemo(() => new Set(commands), [commands]);

  // He opens it at its end. When the rest arrives he stays at the line that he sees.
  const shown = useRef(0);
  useEffect(() => {
    if (text === null || error) { shown.current = 0; return; }
    if (shown.current) {
      list.current?.shift(lines.length - shown.current);
      if (wanting.current) { wanting.current = false; command(-1); }
    } else {
      list.current?.end();
      if (!finding) list.current?.focus();
    }
    shown.current = lines.length;
  }, [text, error]);
  // The rest comes when he looks for it: at the top, and when the part that opened has no prompt to jump to.
  const waits = Boolean(state && SHELLS.has(state.command));
  useEffect(() => { if ((place === 'start' || (waits && !commands.length)) && !whole && lines.length >= SOME) setWhole(true); }, [place, whole, lines, waits, commands]);

  const go = (index: number) => {
    if (!found.length) return;
    const next = (index + found.length) % found.length;
    setAt(next);
    list.current?.show(found[next].line, found[next].from, found[next].to);
  };
  // The last place is the nearest: what he looks for has mostly just been printed.
  useEffect(() => { if (found.length) go(found.length - 1); else setAt(-1); }, [found]);

  // The prompt he jumped to stands in the middle, not at the top: until he scrolls, the next step counts from it.
  const jumped = useRef<{ line: number; top: number } | null>(null);
  const wanting = useRef(false);        // "Command before" found none in the part that opened: it jumps when the rest is here
  const command = (step: -1 | 1) => {
    const top = list.current?.top() ?? 0;
    const from = jumped.current?.top === top ? jumped.current.line : null;
    const next = step < 0 ? commands.findLast((line) => line < (from ?? top)) : commands.find((line) => line > (from ?? top + 1));
    // "Command after" leaves the text where it is while that command is in view.
    if (next !== undefined) { if (step < 0 || !list.current?.sees(next)) list.current?.show(next); jumped.current = { line: next, top: list.current?.top() ?? 0 }; }
    else if (step > 0) list.current?.end();
    else if (!whole && lines.length >= SOME) { wanting.current = true; setWhole(true); }
  };
  const press = (event: KeyboardEvent) => {
    if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); onClose(); }
    else if (event.ctrlKey && event.shiftKey && (event.key === 'ArrowUp' || event.key === 'ArrowDown')) { event.preventDefault(); command(event.key === 'ArrowUp' ? -1 : 1); }
    else if (event.ctrlKey && event.shiftKey && event.code === 'KeyF') { event.preventDefault(); field.current?.focus(); field.current?.select(); }
    else if (event.ctrlKey && event.shiftKey && event.code === 'KeyC') { event.preventDefault(); void copyText(String(document.getSelection())); }
  };
  const none = commands.length ? undefined : 'No prompts to jump to';
  const over = useRef(0);
  return (
    <div className={css.history} data-keys="pc" onKeyDown={press}
      onWheel={({ deltaY }) => { over.current = place === 'end' && deltaY > 0 ? over.current + deltaY : 0; if (over.current > TURNED) onClose(); }}>
      <form className={css.bar} role="search" onSubmit={(event) => { event.preventDefault(); go(at - 1); }}>
        <label className={css.field}>
          <IconSearch size={18} stroke={1.8} aria-hidden="true" />
          <input ref={field} type="search" enterKeyHint="search" value={query} placeholder="Find" aria-label={`Find in ${title}`} autoFocus={finding} autoComplete="off"
            autoCapitalize="off" autoCorrect="off" spellCheck={false} onChange={(event) => { setQuery(event.target.value); if (event.target.value) setWhole(true); else list.current?.left(); }}
            onKeyDown={(event) => { if (event.key === 'Enter' && event.shiftKey) { event.preventDefault(); go(at + 1); } }} />
          <output className={css.count}>{query && (found.length ? `${at + 1} of ${found.length}` : 'Nothing')}</output>
        </label>
        <Button kind="plain" icon={IconChevronUp} label="Previous place" disabled={!found.length} onClick={() => go(at - 1)} />
        <Button kind="plain" icon={IconChevronDown} label="Next place" disabled={!found.length} onClick={() => go(at + 1)} />
        <Button kind="plain" icon={IconLetterCase} label="Capital letters count" pressed={exact} onClick={() => setExact(!exact)} />
        <Button kind="plain" icon={IconX} label="Back to the terminal" onClick={onClose} />
      </form>
      <div className={css.body}>
        {error && <ErrorState error={error} onRetry={() => setRound(round + 1)} />}
        {text === null && !error && <Loading count={8} />}
        {text !== null && !error && <Lines ref={list} lines={lines} found={found} now={found[at] ?? null} prompts={marks} label={`History of ${title}`} onPlace={setPlace} />}
      </div>
      <div className={css.foot} data-foot>
        <Button icon={IconChevronUp} label="Command before" disabled={Boolean(none)} onClick={() => command(-1)} />
        <Button icon={IconChevronDown} label="Command after" disabled={Boolean(none)} onClick={() => command(1)} />
        <span className={css.note}>{none ?? 'Command'}</span>
        {/* It comes and goes while he scrolls: before [Copy all], so that no button moves. */}
        {place !== 'end' && <Button kind="plain" icon={IconArrowBarToDown} label="To the end" onClick={() => list.current?.end()} />}
        <Button disabled={!text} onClick={() => copyText(text ?? '', 'Copied all of it.')}>Copy all</Button>
      </div>
    </div>
  );
}
