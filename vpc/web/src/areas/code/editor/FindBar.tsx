import { closeSearchPanel, findNext, findPrevious, getSearchQuery, replaceAll, replaceNext, setSearchQuery } from '@codemirror/search';
import type { EditorView } from '@codemirror/view';
import { IconChevronDown, IconChevronUp, IconReplace, IconX } from '@tabler/icons-react';
import { useDeferredValue, useEffect, useMemo, useRef, useState } from 'react';
import { Button } from '../../../core/index.ts';
import { useBell, type Bell } from '../work/bell.ts';
import css from './editor.module.css';
import { count, nearest, queryOf, type Wanted } from './find.ts';

const SWITCHES: { key: 'caseSensitive' | 'wholeWord' | 'regexp'; sign: string; label: string }[] = [
  { key: 'caseSensitive', sign: 'Aa', label: 'Capital letters count' }, { key: 'wholeWord', sign: 'ab|', label: 'Whole words' }, { key: 'regexp', sign: '.*', label: 'Regular expression' },
];
const FIELD = { autoComplete: 'off', autoCapitalize: 'off', autoCorrect: 'off', spellCheck: false } as const;

/** Lies over the text: what he looks for, how often it is there, on and back, and behind the arrows what to put in its place. */
export function FindBar({ view, moved }: { view: EditorView; moved: Bell }) {
  useBell(moved);
  const { state } = view;
  const given = getSearchQuery(state);
  const [wanted, setWanted] = useState<Wanted>(() => ({ search: given.search, replace: given.replace, caseSensitive: given.caseSensitive, wholeWord: given.wholeWord, regexp: given.regexp }));
  const [replacing, setReplacing] = useState(false);
  const field = useRef<HTMLInputElement>(null);
  useEffect(() => { field.current?.focus(); field.current?.select(); }, []);
  // Ctrl F with something marked takes that; a change of the text is counted anew, but not before the letter is there.
  useEffect(() => { if (given.search !== wanted.search) setWanted((old) => ({ ...old, search: given.search })); }, [given.search]);
  const query = useMemo(() => queryOf(wanted), [wanted]);
  const settled = useDeferredValue(state);
  const found = useMemo(() => count(settled, query), [settled, query]);
  const change = (patch: Partial<Wanted>) => {
    const next = { ...wanted, ...patch };
    setWanted(next);
    view.dispatch({ effects: setSearchQuery.of(queryOf(next)) });
    if (!('replace' in patch)) nearest(view, queryOf(next));
  };
  const close = () => { closeSearchPanel(view); };
  const wrong = wanted.regexp && wanted.search !== '' && !query.valid;
  const says = wrong ? 'Not an expression' : !wanted.search ? '' : found.all ? `${found.now || '?'} of ${found.all}${found.more ? '+' : ''}` : 'None';
  const none = !found.all;
  return (
    <div className={css.find} role="search" aria-label="Find in this file" onKeyDown={(event) => {
      if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); close(); }
      if (event.key === 'F3') { event.preventDefault(); (event.shiftKey ? findPrevious : findNext)(view); }
    }}>
      <form onSubmit={(event) => { event.preventDefault(); findNext(view); }}>
        <span className={css.wanted}>
          <input ref={field} {...FIELD} {...{ 'main-field': 'true' }} value={wanted.search} placeholder="Find" aria-label="Find" aria-invalid={wrong || undefined} enterKeyHint="search"
            onChange={({ target }) => change({ search: target.value })}
            onKeyDown={(event) => { if (event.key === 'Enter' && event.shiftKey) { event.preventDefault(); findPrevious(view); } }} />
          <output data-wrong={wrong || undefined}>{says}</output>
        </span>
        <Button kind="plain" icon={IconChevronUp} label="Previous" disabled={none} onClick={() => { findPrevious(view); }} />
        <Button kind="plain" submit icon={IconChevronDown} label="Next" disabled={none} />
        <Button kind="plain" icon={IconReplace} label="Replace and more" pressed={replacing} onClick={() => setReplacing(!replacing)} />
        <Button kind="plain" icon={IconX} label="Close" onClick={close} />
      </form>
      {replacing && (
        <form onSubmit={(event) => { event.preventDefault(); replaceNext(view); }}>
          <div className={css.switches} role="group" aria-label="How to look">
            {SWITCHES.map(({ key, sign, label }) => <button key={key} type="button" aria-label={label} title={label} aria-pressed={wanted[key]} onClick={() => change({ [key]: !wanted[key] })}>{sign}</button>)}
          </div>
          {!state.readOnly && (
            <>
              <span className={css.wanted}><input {...FIELD} value={wanted.replace} placeholder="Replace with" aria-label="Replace with" onChange={({ target }) => change({ replace: target.value })} /></span>
              <Button submit disabled={none}>Replace</Button>
              <Button disabled={none} onClick={() => { replaceAll(view); }}>All</Button>
            </>
          )}
        </form>
      )}
    </div>
  );
}
