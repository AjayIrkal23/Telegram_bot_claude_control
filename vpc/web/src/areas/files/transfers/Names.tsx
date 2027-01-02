import { useState } from 'react';
import { Button, Sheet, Toggle } from '../../../core/index.ts';
import { brief } from '../lib/refs.ts';
import type { Ref } from '../types/files.ts';
import { placeName } from './lib/words.ts';
import { answer } from './queue/control.ts';
import { answerCopy } from './queue/copy.ts';
import { useQueue } from './queue/store.ts';
import css from './transfers.module.css';
import type { Copy, Item, Policy } from './types.ts';

/** The three answers for a name that is taken. "Keep both" loses nothing, so it is the main one. */
export function Answers({ onSay }: { onSay: (policy: Policy) => void }) {
  return (
    <>
      <Button onClick={() => onSay('skip')}>Skip</Button>
      <Button kind="danger" onClick={() => onSay('replace')}>Replace</Button>
      <Button kind="primary" autoFocus onClick={() => onSay('both')}>Keep both</Button>
    </>
  );
}

/** Asks about names that are taken, as soon as the first turns up. Closed, the question goes on standing in the strip and on the page Transfers. */
export function NamesSheet() {
  const { items, copies } = useQueue();
  const [later, setLater] = useState<ReadonlySet<number>>(new Set());
  const put = (id: number) => setLater((old) => new Set([...old, id]));
  const first = items.find(({ state, batch }) => state === 'taken' && !later.has(batch));
  if (first) return <ItemSheet first={first} more={items.filter(({ state, batch }) => state === 'taken' && batch === first.batch).length - 1} onClose={() => put(first.batch)} />;
  const copy = copies.find(({ state, id }) => state === 'taken' && !later.has(id));
  return copy ? <CopySheet copy={copy} onClose={() => put(copy.id)} /> : null;
}

/** A name that would fill the title stands whole in the sentence below it, and the title says only what it is about. */
const fits = (name: string): boolean => brief(name) === name;
const titleOf = (name: string): string => (fits(name) ? `${name} is there already` : 'This name is taken');
function Taken({ name, pc, dir }: { name: string; pc: string; dir: Ref }) {
  const place = `${placeName(pc, dir.path)} on ${pc}`;
  return <p className={css.name}>{fits(name) ? `${place} has something with that name.` : <><b>{name}</b>{` is in ${place} already.`}</>} “Keep both” gives the new one a number.</p>;
}

function ItemSheet({ first, more, onClose }: { first: Item; more: number; onClose: () => void }) {
  const [all, setAll] = useState(true);
  return (
    <Sheet open onClose={onClose} title={titleOf(first.name)} pc={first.pc} actions={<Answers onSay={(policy) => answer(first.id, policy, all)} />}>
      <Taken name={first.name} pc={first.pc} dir={first.dir} />
      <div className={css.all}>
        <span>{more ? `The same for ${more} more, and for all that follow` : 'The same for all that follow'}</span>
        <Toggle label="The same for all" checked={all} onChange={setAll} />
      </div>
    </Sheet>
  );
}

function CopySheet({ copy, onClose }: { copy: Copy; onClose: () => void }) {
  const { id, to, dir, files } = copy;
  const there = files.filter(({ code }) => code === 'exists');
  const one = there.length === 1;
  return (
    <Sheet open onClose={onClose} title={one ? titleOf(there[0].name) : `${there.length} of ${files.length} are there already`} pc={to}
      actions={<Answers onSay={(policy) => answerCopy(id, policy)} />}>
      {one ? <Taken name={there[0].name} pc={to} dir={dir} /> : <p>{`${placeName(to, dir.path)} on ${to} has something with these names. “Keep both” gives the new ones numbers.`}</p>}
      {!one && <ul className={css.names}>{there.slice(0, 5).map(({ name, ref }) => <li key={ref.b ?? ref.path}>{name}</li>)}{there.length > 5 && <li>{`and ${there.length - 5} more`}</li>}</ul>}
    </Sheet>
  );
}
