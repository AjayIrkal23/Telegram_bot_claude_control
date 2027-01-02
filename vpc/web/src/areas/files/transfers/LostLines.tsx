import { useRef } from 'react';
import { Button, go, PcScope, usePcs, useSystem } from '../../../core/index.ts';
import { usePlaces } from '../hooks/usePlaces.ts';
import { pathTo } from '../lib/refs.ts';
import { shortPath } from '../lib/words.ts';
import { Line } from './ItemLine.tsx';
import { fitName } from './lib/names.ts';
import { pickedFiles, pickedFolder } from './lib/tree.ts';
import { files, nameOf } from './lib/words.ts';
import { send } from './queue/control.ts';
import { forgetLost, lost, type Lost } from './queue/lost.ts';
import css from './transfers.module.css';

/** What was still to go when the app was closed. Chosen again it goes to the same place; what had begun goes on where it was. */
export function LostLines() {
  const pcs = usePcs();
  const all = lost.use().filter(({ pc }) => pcs.some(({ name }) => name === pc));
  if (!all.length) return null;
  return (
    <section className={css.card} aria-label="Not sent">
      <header className={css.head}><h2>Not sent, because the app was closed</h2></header>
      <ul className={css.lines}>{all.map((one) => <PcScope key={one.id} pc={pcs.find(({ name }) => name === one.pc)!}><LostLine one={one} /></PcScope>)}</ul>
    </section>
  );
}

function LostLine({ one }: { one: Lost }) {
  const { id, pc, from, dir, root, n, name, folder, begun } = one;
  const field = useRef<HTMLInputElement>(null);
  const { home } = usePlaces();
  const words = useSystem();
  const chosen = (list: File[]) => {
    if (!list.length) return;
    const picked = folder ? pickedFolder(list) : pickedFiles(list);
    send(picked, { pc, dir, root });
    // He may choose something else under this note: it stays until what it names has been chosen. A folder is named as on that PC, a file as on this device.
    const top = picked.folders[0]?.[0];
    if (folder ? top && fitName(top, words.path) === name : list.some((file) => file.name === name)) forgetLost(id);
  };
  if (from) {
    return (
      <Line name={nameOf({ name: name || 'What you had selected', files: n })} note={`${begun ? 'The copy was not finished.' : `${from} had not taken over the copy yet.`} Select ${n === 1 && name ? 'it' : 'them'} again.`} detail={`${from} to ${pc}`} tone="wrong">
        <Button onClick={() => { forgetLost(id); go(pathTo(from, dir, false)); }}>Show</Button>
      </Line>
    );
  }
  return (
    <Line name={folder ? name : nameOf({ name, files: n })} note={`${folder ? `${files(n)} of this folder did not leave. Choose it again.` : `${n === 1 ? 'It' : 'They'} did not leave. Choose ${n === 1 ? 'it' : 'them'} again.`}`}
      detail={`to ${pc} ${shortPath(dir.path, home, words)}`} tone="wrong">
      <Button onClick={() => field.current?.click()}>Choose</Button>
      <input ref={field} type="file" multiple hidden aria-label={`${name} for ${pc} again`} {...(folder ? { webkitdirectory: '' } : {})} onChange={({ target }) => { const list = [...(target.files ?? [])]; target.value = ''; chosen(list); }} />
    </Line>
  );
}
