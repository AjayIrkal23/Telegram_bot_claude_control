import { IconRefresh } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { askTap } from '../act/ask.tsx';
import { Button } from '../kit/Button.tsx';
import { Sheet } from '../kit/Sheet.tsx';
import { APP_NAME } from '../name.ts';
import banner from '../shell/banners.module.css';
import { newBuild, notArrived, reload } from '../shell/newBuild.ts';
import { getConfig, getLinks } from '../state/app.ts';
import { holds } from '../state/hold.ts';
import { useAllStates } from '../state/hooks.ts';
import { store } from '../state/store.ts';
import { useBusyWith } from './busy.ts';
import css from './pwa.module.css';

const LATER_MS = 4 * 3_600_000;
/** He said Later: silent until the time is over or the app is opened anew. */
export const later = store(false);
let timer = 0;

function sayLater(): void {
  later.set(true);
  clearTimeout(timer);
  timer = window.setTimeout(() => later.set(false), LATER_MS);
}

/**
 * The dialog about a new version (ui-shell.md 10.3). It comes only when nothing is held (a terminal, a screen, an upload, unsaved text, a
 * change that waits), no sheet is open and nobody types; meanwhile a line says that it is there. Nothing loads anew without his tap.
 */
export function NewVersion() {
  const next = newBuild.use();
  const held = holds.use() > 0;
  const busy = useBusyWith();
  const silent = later.use();
  const failed = notArrived.use();
  const [open, setOpen] = useState(false);
  const guest = [...useAllStates().values()].some((state) => state.guest);          // its key would go with the page
  const may = next !== null && !silent && !failed && !guest;
  useEffect(() => {
    if (!next) setOpen(false);
    else if (may && !held && !busy) setOpen(true);
  }, [next, may, held, busy]);
  if (!next) return null;
  const close = () => { setOpen(false); sayLater(); };
  if (failed || (may && !open && (held || busy === 'sheet'))) {
    return (
      <div className={banner.banner} role="status">
        <IconRefresh size={20} stroke={1.8} aria-hidden="true" />
        <p>{failed ? 'The new version did not arrive. Try again later.' : 'New version, when you are finished here'}</p>
      </div>
    );
  }
  return (
    <Sheet open={open} onClose={close} title={`New version of ${APP_NAME}`}
      actions={<><Button autoFocus onClick={close}>Later</Button><Button kind="primary" onClick={updateNow}>Update now</Button></>}>
      {next.what.length > 0
        ? <ul className={css.news}>{next.what.map((line, i) => <li key={i}>{line}</li>)}</ul>
        : <p>{getConfig().pc} now delivers version {next.build} of this page.</p>}
      <p className={css.calm}>Everything that runs on {getLinks().length === 1 ? getLinks()[0].pc.name : 'your PCs'} goes on. You stay on this page.</p>
    </Sheet>
  );
}

/** From "This app", from a card and from the dialog, which may be open when an upload begins: with a hold it says first what that means. */
export async function updateNow(): Promise<void> {
  const costs = [
    holds.get() > 0 && 'Something is still open here. What runs on a PC goes on. An upload stops: choose the same file again and it goes on where it was. Text that is not saved is lost.',
    getLinks().some((link) => link.get().guest) && 'This browser is connected only for today: it has to be connected again afterwards.',
  ].filter(Boolean);
  if (costs.length && !await askTap(null, { title: 'Update now?', does: 'Update now', text: costs.join(' ') })) return;
  reload();
}
