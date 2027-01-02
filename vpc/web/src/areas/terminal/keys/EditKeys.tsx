import { IconArrowDown, IconArrowUp, IconTrash } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, Section, Segmented, Sheet } from '../../../core/index.ts';
import { useKeyRow } from '../lib/kept.ts';
import css from './keys.module.css';
import { added, keyOf, MORE, moved, ownText, USUAL, type Pages } from './keys.ts';

/** Which keys stand in the row, on which page and in which order. Every change counts at once, on all his devices. */
export function EditKeys({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [pages, setPages] = useKeyRow();
  const [page, setPage] = useState<keyof Pages>('first');
  const [typed, setTyped] = useState('');
  const [wrong, setWrong] = useState('');
  const add = (id: string) => {
    const next = added(pages, id);
    if (typeof next === 'string') { setWrong(next); return; }
    setWrong('');
    setTyped('');
    setPages(next);
  };
  const addText = () => { const own = ownText(typed); if (typeof own === 'string') setWrong(own); else add(own.id); };
  const there = new Set([...pages.first, ...pages.second]);
  const other = page === 'first' ? '2nd page' : '1st page';
  // At the end of what scrolls, not at the foot of the sheet: there it stood over the keys to add.
  const reset = <Button onClick={() => { setWrong(''); setPages(null); }}>Back to the first order</Button>;
  return (
    <Sheet open={open} onClose={onClose} title="Key row">
      <Segmented label="Page" value={page} onChange={setPage} options={[{ v: 'first', label: '1st page' }, { v: 'second', label: '2nd page' }]} />
      <ul className={css.list}>
        {pages[page].map((id, at) => {
          const { label, name } = keyOf(id)!;
          return (
            <li key={id}>
              <span className={css.cap} data-cut title={name}>{label}</span>
              <span className={css.grow} />
              <Button kind="plain" icon={IconArrowUp} label={`${name} forward`} disabled={at === 0} onClick={() => setPages(moved(pages, id, 'left'))} />
              <Button kind="plain" icon={IconArrowDown} label={`${name} back`} disabled={at === pages[page].length - 1} onClick={() => setPages(moved(pages, id, 'right'))} />
              <button type="button" className={css.page} aria-label={`${name} to the ${other}`} onClick={() => setPages(moved(pages, id, 'page'))}>{page === 'first' ? '→ 2' : '→ 1'}</button>
              <Button kind="plain" icon={IconTrash} label={`Take ${name} away`} onClick={() => setPages(moved(pages, id, 'away'))} />
            </li>
          );
        })}
      </ul>
      <Section title="Add">
        <div className={css.choice}>
          {[...USUAL.first, ...USUAL.second, ...MORE.map(({ id }) => id)].filter((id) => !there.has(id)).map((id) => (
            <button key={id} type="button" aria-label={`Add ${keyOf(id)!.name}`} onClick={() => add(id)}>{keyOf(id)!.label}</button>
          ))}
        </div>
        <form className={css.own} onSubmit={(event) => { event.preventDefault(); addText(); }}>
          <input value={typed} onChange={(event) => setTyped(event.target.value)} placeholder="Own text" aria-label="A text of your own" autoComplete="off" autoCapitalize="off"
            autoCorrect="off" spellCheck={false} />
          <Button submit>Add</Button>
        </form>
        {wrong && <p role="alert" className={css.wrong}>{wrong}</p>}
      </Section>
      <div className={css.reset}>{reset}</div>
    </Sheet>
  );
}
