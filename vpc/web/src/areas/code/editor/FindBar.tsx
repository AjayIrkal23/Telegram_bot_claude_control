import { closeSearchPanel, findNext, findPrevious, getSearchQuery, replaceAll, replaceNext, setSearchQuery } from '@codemirror/search';
import type { EditorView } from '@codemirror/view';
import { IconChevronDown, IconChevronUp, IconReplace, IconX } from '@tabler/icons-react';
import { useDeferredValue, useEffect, useMemo, useRef, useState } from 'react';
import { Button } from '../../../core/index.ts';
import type { Typing } from '../types/page.ts';
import { useBell, type Bell } from '../work/bell.ts';
import css from './editor.module.css';
import { asMarked, count, nearest, queryOf, type Wanted } from './find.ts';
import { answered, heldAs } from './guard.ts';

const SWITCHES: { key: 'caseSensitive' | 'wholeWord' | 'regexp'; sign: string; label: string }[] = [
  { key: 'caseSensitive', sign: 'Aa', label: 'Capital letters count' }, { key: 'wholeWord', sign: 'ab|', label: 'Whole words' }, { key: 'regexp', sign: '.*', label: 'Regular expression' },
];
const FIELD = { autoComplete: 'off', autoCapitalize: 'off', autoCorrect: 'off', spellCheck: false } as const;

/** Stands above the text: what he looks for, how often it is there, on and back, and behind the arrows what to put in its place. */
export function FindBar({ view, moved, onTyping }: { view: EditorView; moved: Bell; onTyping: (typing: Typing) => void }) {
  useBell(moved);
  useBell(answered);
  const { state } = view;
  /** What the editor looks for. An expression of it may be held back (guard.ts). */
  const given = getSearchQuery(state);
  const held = heldAs(given);
  const [wanted, setWanted] = useState<Wanted>(() => ({ search: asMarked(state, given), replace: given.replace, caseSensitive: given.caseSensitive, wholeWord: given.wholeWord, regexp: given.regexp }));
  // A switch that is on changes what is found, so he has to see it.
  const [replacing, setReplacing] = useState(() => given.caseSensitive || given.wholeWord || given.regexp);
  const field = useRef<HTMLInputElement>(null);
  const [taken, setTaken] = useState(0);
  // All of it is marked, so that the next letter takes its place.
  useEffect(() => { field.current?.focus(); field.current?.select(); }, [taken]);
  const query = useMemo(() => queryOf(wanted), [wanted]);
  /** He has changed what he looks for, and the next place is still to come into view. */
  const looking = useRef(false);
  const put = (next: Wanted, look = false) => {
    looking.current = look;
    setWanted(next);
    view.dispatch({ effects: setSearchQuery.of(queryOf(next)) });
  };
  useEffect(() => {
    // Ctrl F with something marked takes that, but the library then forgets what comes in its place, which the field still shows: both are said again.
    if (!given.eq(query)) { put({ ...wanted, search: asMarked(state, given) }); setTaken(taken + 1); return; }
    const now = getSearchQuery(view.state);
    if (heldAs(now) === 'waiting') return;         // the jump waits with it
    if (looking.current && !view.hasFocus) nearest(view, now);         // back in the text, his cursor stays where he has set it
    looking.current = false;
  }, [given]);
  // A change of the text is counted anew, but not before the letter is there.
  const settled = useDeferredValue(state);
  // What is put off may be a text that the expression has not been through: the last figure stands until both are of one text.
  const figure = useRef({ all: 0, now: 0, more: false });
  const found = useMemo(() => (held === 'waiting' || settled.doc !== state.doc ? figure.current : (figure.current = count(settled, given))), [settled, given, state.doc]);
  const change = (patch: Partial<Wanted>) => {
    // An emptied field leaves nothing marked: the last letter that it held would stay, and count as "1 marked".
    if (patch.search === '') view.dispatch({ selection: { anchor: view.state.selection.main.from } });
    put({ ...wanted, ...patch }, !('replace' in patch));
  };
  const close = () => { closeSearchPanel(view); };
  // Short: on a phone it stands beside what he types, in half of a line.
  const wrong = !wanted.regexp || !wanted.search ? '' : !query.valid ? 'Not valid' : given.eq(query) && held === 'slow' ? 'Too slow' : '';
  const says = wrong || (!wanted.search ? '' : found.all ? `${found.now || '?'} of ${found.all}${found.more ? '+' : ''}` : held ? '' : 'None');
  const none = !found.all || !given.eq(query) || !given.valid;
  const go = (back: boolean) => { if (!none) (back ? findPrevious : findNext)(view); };
  return (
    <div className={css.find} role="search" aria-label="Find in this file" onFocus={() => onTyping('field')} onBlur={() => onTyping(null)} onKeyDown={(event) => {
      if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); close(); }
      if (event.key === 'F3') { event.preventDefault(); go(event.shiftKey); }
    }}>
      <form onSubmit={(event) => { event.preventDefault(); go(false); }}>
        <span className={css.wanted}>
          <input ref={field} {...FIELD} {...{ 'main-field': 'true' }} value={wanted.search} placeholder="Find" aria-label="Find" aria-invalid={Boolean(wrong) || undefined} enterKeyHint="search"
            onChange={({ target }) => change({ search: target.value })}
            onKeyDown={(event) => { if (event.key === 'Enter' && event.shiftKey) { event.preventDefault(); go(true); } }} />
          <output data-wrong={Boolean(wrong) || undefined}>{says}</output>
        </span>
        <Button kind="plain" icon={IconChevronUp} label="Previous" disabled={none} onClick={() => go(true)} />
        <Button kind="plain" submit icon={IconChevronDown} label="Next" disabled={none} />
        <Button kind="plain" icon={IconReplace} label="Replace and more" pressed={replacing} onClick={() => setReplacing(!replacing)} />
        <Button kind="plain" icon={IconX} label="Close" onClick={close} />
      </form>
      {replacing && (
        <form onSubmit={(event) => { event.preventDefault(); if (!none) replaceNext(view); }}>
          <div className={css.switches} role="group" aria-label="How to look">
            {SWITCHES.map(({ key, sign, label }) => <button key={key} type="button" aria-label={label} title={label} aria-pressed={wanted[key]} onClick={() => change({ [key]: !wanted[key] })}>{sign}</button>)}
          </div>
          {!state.readOnly && (
            <>
              <span className={css.wanted}><input {...FIELD} value={wanted.replace} placeholder="With" aria-label="Replace with" onChange={({ target }) => change({ replace: target.value })} /></span>
              <Button submit disabled={none}>Replace</Button>
              <Button disabled={none} onClick={() => { replaceAll(view); }}>All</Button>
            </>
          )}
        </form>
      )}
    </div>
  );
}
