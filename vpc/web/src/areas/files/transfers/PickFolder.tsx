import { Button, ErrorState, Loading, PcScope, requestUnlock, Sheet, useLink, usePc, usePcs, useSession } from '../../../core/index.ts';
import { useWalk, Walk } from '../browse/Walk.tsx';
import { usePlaces } from '../hooks/usePlaces.ts';
import type { Ref } from '../types/files.ts';
import { recent } from './lib/recent.ts';
import { placeName } from './lib/words.ts';

/** `does`: what the button does, before the name of the folder: "Copy to", or "Choose" where another button acts afterwards. */
type PickProps = { pc: string; title: string; does: 'Copy to' | 'Choose'; onPick: (dir: Ref) => void; onClose: () => void };

/** Chooses a folder on a PC, which need not be the one of the page: "Copy to Downloads" on girni. It begins where files went last, else in Downloads. */
export function PickFolder(props: PickProps) {
  const pc = usePcs().find(({ name }) => name === props.pc)!;
  return <PcScope pc={pc}><Begin {...props} /></PcScope>;
}

function Begin(props: PickProps) {
  const pc = usePc();
  const link = useLink();
  const { unlocked, state } = useSession();
  const { places, error, retry } = usePlaces();
  const from = recent().folders[pc.name]?.[0] ?? (places && { path: (places.find(({ id }) => id === 'downloads') ?? places.find(({ id }) => id === 'home'))?.path ?? '/' });
  if (unlocked && from) return <Pick {...props} from={from} />;
  return (
    <Sheet open onClose={props.onClose} title={props.title} pc={pc.name} actions={!unlocked && state !== 'offline' && link && <Button kind="primary" onClick={() => requestUnlock(link)}>{`Unlock ${pc.name}`}</Button>}>
      {state === 'offline' ? <p>{`${pc.name} does not answer.`}</p> : !unlocked ? <p>{`${pc.name} is locked.`}</p> : error ? <ErrorState error={error} onRetry={retry} /> : <Loading count={3} />}
    </Sheet>
  );
}

function Pick({ title, does, onPick, onClose, from }: PickProps & { from: Ref }) {
  const pc = usePc();
  const { here, ready, walk } = useWalk(from, false);
  return (
    <Sheet open wide onClose={onClose} title={title} pc={pc.name} actions={<Button kind="primary" disabled={!ready} onClick={() => onPick(here)}>{`${does} ${placeName(pc.name, here.path)}`}</Button>}>
      <Walk {...walk} />
    </Sheet>
  );
}
