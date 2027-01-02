import { useState } from 'react';
import { Button, Sheet, Toggle, usePc, useSystem } from '../../../core/index.ts';
import { useWalk, Walk } from '../browse/Walk.tsx';
import { useFilesAct } from '../hooks/useFiles.ts';
import { brief, countOf, many, one } from '../lib/refs.ts';
import { placeName } from '../transfers/lib/words.ts';
import type { Ref } from '../types/files.ts';
import css from './actions.module.css';
import type { ItemsProps } from './Dialogs.tsx';

/** Where to copy or move it: he walks through the folders to the place. The PC does it as a job, which the bar of the app shows. */
export function DestSheet({ items, root, kind, from, onClose, onDone, onFail }: ItemsProps & { kind: 'copy' | 'move'; from: Ref }) {
  const pc = usePc();
  const { path } = useSystem();
  const run = useFilesAct(root);
  const { here, ready, walk } = useWalk(from, root);
  const [overwrite, setOverwrite] = useState(false);
  const word = kind === 'copy' ? 'Copy' : 'Move';
  // Never the home folder's own name, which on mercy is that of the PC: "Move to mercy" would name the wrong thing.
  const place = placeName(pc.name, here.path);
  // Into itself would never end, and to where it lies nothing has to move.
  const inside = items.some(({ ref, type }) => type === 'dir' && (here.path === ref.path || here.path.startsWith(path.join(ref.path, ''))));
  const senseless = inside || items.every(({ ref }) => path.folder(ref.path) === here.path);
  const start = async () => {
    try { onDone(await run(kind, { ...many(items.map(({ ref }) => ref)), ...one('dest', here), overwrite }, { vars: { n: countOf(items) } })); } catch (failed) { onFail(failed, items); throw failed; }
  };
  return (
    <Sheet open wide onClose={onClose} title={`${word} ${brief(countOf(items))}`} pc={pc.name} danger={root}
      actions={<Button kind="primary" disabled={!ready || senseless} onClick={start}>{`${word} to ${place}`}</Button>}>
      <Walk {...walk} />
      <div className={css.switch}><span>Replace what has the same name</span><Toggle label="Replace what has the same name" checked={overwrite} onChange={setOverwrite} /></div>
    </Sheet>
  );
}
