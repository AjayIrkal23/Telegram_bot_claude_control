import { Button, go, HoldButton, Sheet, usePc, useSystem } from '../../../core/index.ts';
import { pathTo } from '../lib/refs.ts';
import type { Ref } from '../types/files.ts';
import css from './actions.module.css';

/** The way into the same pages as root. Held, because nothing there is protected from him any more. */
export function RootSheet({ to, why, onClose }: { to: Ref; why?: string; onClose: () => void }) {
  const pc = usePc();
  const { root } = useSystem();
  return (
    <Sheet open danger onClose={onClose} title={`Open as ${root}`} pc={pc.name}
      actions={<><HoldButton word={pc.name} onHold={() => { onClose(); go(pathTo(pc.name, to, true)); }}>{`Hold to open as ${root} on ${pc.name}`}</HoldButton><Button wide autoFocus onClick={onClose}>Cancel</Button></>}>
      <p className={css.path}>{to.path}</p>
      <p className={css.note}>{`${why ? `${why} ` : ''}As ${root} you can read, change and delete every file of ${pc.name}, also those that it needs to start.`}</p>
    </Sheet>
  );
}
