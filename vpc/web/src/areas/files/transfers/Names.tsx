import { useState } from 'react';
import { Button, Sheet, Toggle } from '../../../core/index.ts';
import { brief } from '../lib/refs.ts';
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

function ItemSheet({ first, more, onClose }: { first: Item; more: number; onClose: () => void }) {
  const [all, setAll] = useState(true);
  return (
    <Sheet open onClose={onClose} title={`${brief(first.name)} is there already`} pc={first.pc} actions={<Answers onSay={(policy) => answer(first.id, policy, all)} />}>
      <p>{`${placeName(first.pc, first.dir.path)} has something with that name. “Keep both” gives the new one a number.`}</p>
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
    <Sheet open onClose={onClose} title={one ? `${brief(there[0].name)} is there already` : `${there.length} of ${files.length} are there already`} pc={to}
      actions={<Answers onSay={(policy) => answerCopy(id, policy)} />}>
      <p>{`${placeName(to, dir.path)} on ${to} has something with ${one ? 'that name' : 'these names'}. “Keep both” gives the new ${one ? 'one a number' : 'ones numbers'}.`}</p>
      {!one && <ul className={css.names}>{there.slice(0, 5).map(({ name, ref }) => <li key={ref.b ?? ref.path}>{name}</li>)}{there.length > 5 && <li>{`and ${there.length - 5} more`}</li>}</ul>}
    </Sheet>
  );
}
