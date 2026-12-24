import { useRef, useState } from 'react';
import { Button, formatBytes, formatWhen, go, PcScope, Sheet, useAct, usePcs, useSystem } from '../../../core/index.ts';
import { fetchFiles } from '../download.ts';
import { usePlaces } from '../hooks/usePlaces.ts';
import { pathTo, refOf, within } from '../lib/refs.ts';
import { shortPath } from '../lib/words.ts';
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
        {past.map((one) => <PcScope key={`${one.pc} ${one.row.id}`} pc={pcs.find(({ name }) => name === one.pc)!}><PastLine past={one} /></PcScope>)}
      </ul>
    </section>
  );
}

function PastLine({ past }: { past: Past }) {
  const { pc, row, n, bytes } = past;
  const { home } = usePlaces();
  const words = useSystem();
  const act = useAct();
  const { state, dir, code, size, done, root = false } = row;
  const folder = refOf(row.folder, row.folder_b);
  const name = n > 1 ? files(n) : nameOf(row);
  const at = size ? percent(done / size) : formatBytes(done);
  const way = `${wayOf(past)} ${shortPath(row.folder, home, words)}`;
  const when = formatWhen(row.ended ?? row.started);
  const said = state === 'waiting' && row.peer ? `${row.files_done ?? 0} of ${row.files} came through so far.` : state === 'waiting' ? (dir === 'down' ? `Broke off at ${at}. The browser goes on with it.` : `Stopped at ${at}. Choose it again and it goes on.`)
    : state === 'cancelled' ? `Stopped at ${at}`
      : row.peer ? `${row.files_done ?? 0} of ${row.files} came through. ${why(code, pc, row.peer)}` : code === 'cut' && dir === 'down' ? `Broke off after ${at}. A zip begins anew.` : why(code, pc);
  // A file that the page can name goes once more by itself. A zip has no one name: he chooses again what goes into it.
  const again = dir === 'down' && !row.peer && size !== undefined && (state === 'failed' || state === 'cancelled') && row.via === 'app';
  return (
    <Line name={name} tone={state === 'done' ? 'done' : state === 'failed' ? 'wrong' : undefined}
      note={state === 'done' ? `${way}, ${formatBytes(bytes)}, ${when}${row.checked === false ? ', could not be compared' : ''}` : said}
      detail={state === 'done' ? undefined : `${way}, ${when}`}>
      {state === 'waiting' && dir === 'up' && !row.peer && !root && <ChooseAgain row={row} pc={pc} />}
      {again && <Button onClick={() => fetchFiles([within(folder, { name: row.name }, words.path)], { pc, root, act })}>Try again</Button>}
      {(state === 'done' || row.peer) && <Button kind="plain" onClick={() => go(pathTo(pc, folder, root))}>Show</Button>}
    </Line>
  );
}

/** The browser has lost its handle of the file with the reload. Name, size and time say whether the file that he chooses is the same: then it goes on. */
function ChooseAgain({ row, pc }: Old) {
  const field = useRef<HTMLInputElement>(null);
  const [other, setOther] = useState<File | null>(null);
  const to = { pc, dir: refOf(row.folder, row.folder_b) };
  const go_ = (file: File) => send(pickedFiles([new File([file], row.name, { type: file.type, lastModified: file.lastModified })]), to);
  const chosen = async (file: File | undefined) => {
    if (!file) return;
    if (await rowOf(row.folder, row.name, file.size, timeOf(file)) === row.id) go_(file); else setOther(file);
  };
  return (
    <>
      <Button onClick={() => field.current?.click()}>Choose</Button>
      <input ref={field} type="file" hidden aria-label={`${row.name} again`} onChange={({ target }) => { void chosen(target.files?.[0]); target.value = ''; }} />
      <Sheet open={other !== null} onClose={() => setOther(null)} title="That is another file" pc={pc}
        actions={<><Button onClick={() => setOther(null)}>Cancel</Button><Button kind="primary" onClick={() => { go_(other!); setOther(null); }}>Send it</Button></>}>
        <p>{`${other?.name ?? ''} is not the ${row.name} that was stopped, or it was changed since. Sent now, it begins anew.`}</p>
      </Sheet>
    </>
  );
}
