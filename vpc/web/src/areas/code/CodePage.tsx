import { useEffect, useState } from 'react';
import { Button, Empty, Loading, requestUnlock, Screen, useLink, useLinkState, usePc, useTopic } from '../../core/index.ts';
import { NoAnswer } from '../overview/Unread.tsx';
import { placeIn } from './editor/commands.ts';
import { Held } from './frame/Held.tsx';
import { Workbench } from './frame/Workbench.tsx';
import { useDesk } from './hooks/useDesk.ts';
import { useHeld } from './hooks/useLock.ts';
import { openDesk } from './work/desk.ts';
import { answers } from './work/versions.ts';

/**
 * `[pc, 'files', 'code', path?, line?, 'root'?]`: a file, or the folder of a project (contracts 17). An address counts once: whoever comes back to it finds the page as he
 * left it, not at the line from which he began.
 */
export default function CodePage({ rest: [path, line, who] }: { rest: string[] }) {
  const { name } = usePc();
  const { unlocked, state } = useLinkState();
  const held = useHeld(name);
  return (
    <Screen fill>
      {unlocked ? <Opened key={name} pc={name} path={path} line={line} root={who === 'root'} />
        : held ? <Held key={held.key} desk={openDesk(name)!} file={held} /> : state === 'offline' ? <NoAnswer /> : <Locked pc={name} waits={state === 'connecting'} />}
    </Screen>
  );
}

/** Texts and drafts stand behind the unlock. They stay in memory, so nothing that he typed is lost by a lock. */
function Locked({ pc, waits }: { pc: string; waits: boolean }) {
  const link = useLink();
  useTopic('code_files', { paths: [] });                // it needs the unlock, so the core asks for it by itself
  if (waits) return <Loading shape="block" />;
  const desk = openDesk(pc);
  const unsaved = desk?.files.filter((file) => file.phase === 'open' && file.dirty) ?? [];
  const without = unsaved.some((file) => file.draft === 'cannot' || desk!.drafts.may(file) !== 'kept');
  const note = !unsaved.length ? undefined : `${unsaved.length === 1 ? 'One file is not saved. It is' : `${unsaved.length} files are not saved. They are`} here again after the unlock.${
    !without ? '' : unsaved.length === 1 ? ' There is no draft of it: keep this page open.' : ' Not all have a draft: keep this page open.'}`;
  return <Empty text={`${pc} is locked.`} note={note} action={<Button kind="primary" onClick={() => { if (link) void requestUnlock(link); }}>{`Unlock ${pc}`}</Button>} />;
}

function Opened({ pc, path, line, root }: { pc: string; path?: string; line?: string; root: boolean }) {
  const desk = useDesk(pc);
  const { state } = useLinkState();
  // Until the address is taken the start page does not stand there: for one frame it would, and ask the PC for its folders.
  const [coming, setComing] = useState(() => Boolean(path) && history.state?.codeSeen !== path);
  useEffect(() => {
    setComing(false);
    if (!path || history.state?.codeSeen === path) return;
    const seen = (codeSeen?: string) => history.replaceState({ ...history.state, codeSeen }, '');
    seen(path);
    desk.arrive(path, { root, place: placeIn(line ?? '') ?? undefined }).catch(() => seen());        // locked in this very moment: it counts again after the unlock
  }, [desk, path, line, root]);
  // A draft can bring back a tab that this device had forgotten, so the drafts are asked first.
  useEffect(() => {
    void desk.ready.then(() => {
      if (state === 'ready') answers(desk);
      for (const file of [desk.active, desk.second]) if (file?.phase === 'waiting') void desk.read(file);
    });
  }, [desk, state]);
  return <Workbench desk={desk} coming={coming} />;
}
