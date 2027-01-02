import { saveFile, toast, url } from '../../core/index.ts';
import { many } from './lib/refs.ts';
import { withoutLeaving } from './transfers/lib/leaving.ts';
import { followRows } from './transfers/queue/rows.ts';
import type { Ref } from './types/files.ts';

type From = { pc: string; root: boolean; act: (id: string, args: object) => Promise<any> };

/**
 * Files on their way to this device. The only place of the app where one goes out. One file as it is, a folder or several as a zip, straight from the PC; the
 * browser or Telegram saves it and shows how far it is. Answers with the row in the list of the PC.
 */
export async function fetchFiles(refs: Ref[], { pc, root, act }: From): Promise<string | undefined> {
  const { url: path, name, id } = await act(root ? 'rfiles.download' : 'files.download', many(refs));
  saveFile(url(pc, path), name, withoutLeaving);
  return id;
}

const NOT_BEGUN = 60_000;

/** When the download with this row has ended, well or not. `false`: it never began, he or the browser has said no. */
const ended = (pc: string, id: string): Promise<boolean> => new Promise((done) => {
  const timer = window.setTimeout(() => { end(); done(false); }, NOT_BEGUN);
  const end = followRows(pc, (rows) => {
    const row = rows.find((one) => one.id === id);
    if (!row) return;
    clearTimeout(timer);
    // One that waits has lost its line: the browser goes on with it by itself, and the next one need not wait for that.
    if (row.state !== 'running') { end(); done(true); }
  });
});

/** One after the other, each as a file of its own (a folder as its zip): a phone keeps them apart, and one that breaks off goes on by itself. */
export async function fetchEach(refs: Ref[], from: From): Promise<void> {
  for (const [i, ref] of refs.entries()) {
    const id = await fetchFiles([ref], from);
    const left = refs.length - i - 1;
    if (left && id && !await ended(from.pc, id)) {
      toast(`The download did not begin. ${left} more ${left === 1 ? 'was' : 'were'} not asked for.`, 'warn', from.pc);
      return;
    }
  }
}
