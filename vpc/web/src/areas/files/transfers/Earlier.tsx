import { useRef, useState } from 'react';
import { Button, formatBytes, formatWhen, go, PcScope, useAct, usePcs, useSystem } from '../../../core/index.ts';
import { fetchFiles } from '../download.ts';
import { usePlaces } from '../hooks/usePlaces.ts';
import { pathTo, refOf, within } from '../lib/refs.ts';
import { shortPath } from '../lib/words.ts';
import { AnotherFile } from './AnotherFile.tsx';
import { Line } from './ItemLine.tsx';
import { pastOf, wayOf, type Old, type Past } from './lib/earlier.ts';
import { rowOf, timeOf } from './lib/names.ts';
import { pickedFiles } from './lib/tree.ts';
import { files, nameOf, percent, why } from './lib/words.ts';
import { send } from './queue/control.ts';
import css from './transfers.module.css';

/** What is over, of both PCs and in both directions, with what went through the chat. */
export function Earlier({ rows }: { rows: Old[] }) {
  const pcs = usePcs();
  const past = pastOf(rows);
  if (!past.length) return null;
  return (
    <section className={css.card} data-card aria-label="Earlier">
      <header className={css.head}><h2>Earlier</h2></header>
      <ul className={css.lines}>
        {past.map((one) => <PcScope key={`${one.pc} ${one.row.id}`} pc={pcs.find(({ name }) => name === (one.there ? one.row.peer : one.pc))!}><PastLine past={one} /></PcScope>)}
      </ul>
    </section>
  );
}

function PastLine({ past }: { past: Past }) {
  const { pc, row, there, n, bytes } = past;
  const { home } = usePlaces();
  const words = useSystem();
  const act = useAct();
  const { state, dir, code, size, done, root = false } = row;
  // The folder in which it came to lie. Of a copy only the row of its target knows that; the one of its source names the folder that it left.
  const seen = there ?? row;
  const folder = refOf(seen.folder, seen.folder_b);
  const name = n > 1 ? files(n) : nameOf(row);
  const at = size ? percent(done / size) : formatBytes(done);
  const path = shortPath(seen.folder, home, words);
  const way = dir === 'down' && !there && (row.peer !== undefined || row.via === 'chat') ? `from ${pc} ${path} to ${row.peer ?? 'the chat'}` : `${wayOf(past)} ${path}`;
  const when = formatWhen(row.ended ?? row.started);
  const said = state === 'waiting' && row.peer ? `${row.files_done ?? 0} of ${row.files} came through so far.` : state === 'waiting' ? (dir === 'down' ? `Broke off at ${at}. The browser goes on with it.` : `Stopped at ${at}. Choose it again and it goes on.`)
    : state === 'cancelled' ? `Stopped at ${at}`
      : row.peer ? `${row.files_done ?? 0} of ${row.files} came through. ${why(code, pc, row.peer)}` : code === 'cut' && dir === 'down' && size === undefined ? `Broke off after ${at}. A zip begins anew.` : why(code, pc);
  // A file that the page can name goes once more by itself. A zip has no one name: he chooses again what goes into it.
  const again = dir === 'down' && !row.peer && size !== undefined && (state === 'failed' || state === 'cancelled') && row.via === 'app';
  return (
    <Line name={name} tone={state === 'done' ? 'done' : state === 'failed' ? 'wrong' : undefined}
      note={state === 'done' ? `${way}, ${formatBytes(bytes)}, ${when}${row.checked === false ? ', could not be compared' : ''}` : said}
      detail={state === 'done' ? undefined : `${way}, ${when}`}>
      {(state === 'waiting' || (state === 'failed' && row.via === 'app')) && dir === 'up' && !row.peer && !root && <ChooseAgain row={row} pc={pc} />}
      {again && <Button onClick={() => fetchFiles([within(folder, { name: row.name }, words.path)], { pc, root, act })}>Try again</Button>}
      {(state === 'done' || row.peer) && <Button kind="plain" onClick={() => go(pathTo(there ? row.peer! : pc, folder, Boolean(seen.root)))}>Show</Button>}
    </Line>
  );
}

/** The browser has lost its handle of the file with the reload. Name, size and time say whether the file that he chooses is the same: then it goes on. */
function ChooseAgain({ row, pc }: Old) {
  const field = useRef<HTMLInputElement>(null);
  const [other, setOther] = useState<File | null>(null);
  const dir = refOf(row.folder, row.folder_b);
  const chosen = async (file: File | undefined) => {
    if (!file) return;
    if (await rowOf(row.folder, row.name, file.size, timeOf(file)) !== row.id) { setOther(file); return; }
    // On that PC it has the name of the row, which may be another one than here.
    send(pickedFiles([new File([file], row.name, { type: file.type, lastModified: file.lastModified })]), { pc, dir });
  };
  return (
    <>
      {/* After "The disk is full." a mere "Choose" would leave open what. */}
      <Button onClick={() => field.current?.click()}>{row.state === 'failed' ? 'Choose the file' : 'Choose'}</Button>
      <input ref={field} type="file" hidden aria-label={`${row.name} again`} onChange={({ target }) => { void chosen(target.files?.[0]); target.value = ''; }} />
      <AnotherFile file={other} name={row.name} pc={pc} dir={dir} onClose={() => setOther(null)} />
    </>
  );
}
