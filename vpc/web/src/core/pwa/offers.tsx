import { useState } from 'react';
import { Button } from '../kit/Button.tsx';
import { Sheet } from '../kit/Sheet.tsx';
import { APP_NAME } from '../name.ts';
import { canInstall, install, installed, installWay, type InstallWay } from '../shell/install.ts';
import { getLinks } from '../state/app.ts';
import { holds } from '../state/hold.ts';
import { present, toast } from '../state/overlays.ts';
import { inTelegram } from '../telegram/telegram.ts';
import type { Link } from '../types/link.ts';
import { calm } from './busy.ts';
import { InstallSteps, OFFERED } from './Install.tsx';
import { mayOffer, noteOffer } from './opening.ts';
import { askBrowser, pushes, pushWay, renewPush, switchOn } from './push.ts';
import css from './pwa.module.css';

const key = (what: string) => `vpc.offered.${what}`;
/** Each offer comes once. Kept nowhere (a private window) counts as asked: better never than at every opening. */
function firstTime(what: string): boolean {
  try {
    if (localStorage.getItem(key(what))) return false;
    localStorage.setItem(key(what), '1');
    return true;
  } catch {
    return false;
  }
}

const BY_HAND: InstallWay[] = ['offered', 'ios', 'mac'];

/** After an unlock, when its sheet and the passkey's have gone and nothing is open that this would lie over. */
export async function offerNext(link: Link): Promise<void> {
  if (inTelegram) return;                                  // there it is neither installed nor notified
  await renewPush(link);
  await calm();
  if (!mayOffer() || holds.get() > 0 || !link.get().unlocked || getLinks().some((one) => one.get().guest)) return;
  const way = installWay(canInstall.get());
  if (BY_HAND.includes(way) && firstTime('install')) {
    noteOffer();
    await present<void>((done) => <InstallOffer way={way} done={done} />);
  } else if (installed() && pushWay() === 'ok' && pushes.get()[link.pc.name]?.choice?.kinds === null && firstTime('push')) {
    noteOffer();
    await present<void>((done) => <PushOffer done={done} />);
  }
}

function useEnd(done: () => void): [boolean, () => void] {
  const [open, setOpen] = useState(true);
  return [open, () => { setOpen(false); done(); }];
}

function InstallOffer({ way, done }: { way: InstallWay; done: () => void }) {
  const [open, end] = useEnd(done);
  const asks = way === 'offered';
  return (
    <Sheet open={open} onClose={end} title={`Install ${APP_NAME}`} actions={asks
      ? <><Button autoFocus onClick={end}>Not now</Button><Button kind="primary" onClick={async () => { await install(); end(); }}>Install</Button></>
      : <Button kind="primary" autoFocus onClick={end}>OK</Button>}>
      <p className={css.lead}>{OFFERED}</p>
      {asks ? <p className={css.calm}>Later you find it under Settings, This app.</p> : <InstallSteps way={way} />}
    </Sheet>
  );
}

function PushOffer({ done }: { done: () => void }) {
  const [open, end] = useEnd(done);
  const accept = async () => {
    try {
      if (!await askBrowser()) return;
      const links = getLinks().filter((link) => link.get().unlocked);
      for (const link of links) await switchOn(link);
      toast('Switched on. What you hear stands under Settings, This app.');
    } finally {
      end();
    }
  };
  return (
    <Sheet open={open} onClose={end} title="Notifications here?"
      actions={<><Button autoFocus onClick={end}>Not now</Button><Button kind="primary" onClick={accept}>Switch on</Button></>}>
      <p className={css.lead}>Shall your PCs tell you here when a job has ended or somebody wants in?</p>
      <p className={css.calm}>Also while the app is closed.</p>
    </Sheet>
  );
}
