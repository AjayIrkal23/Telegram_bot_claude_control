import { useEffect } from 'react';
import { ErrorState, Loading, Screen, useLinkState, usePc, useTopic, VpcError } from '../../core/index.ts';
import { placeIn } from './editor/commands.ts';
import { Workbench } from './frame/Workbench.tsx';
import { useDesk } from './hooks/useDesk.ts';

/**
 * `[pc, 'files', 'code', path?, line?, 'root'?]`: a file, or the folder of a project (contracts 17). An address counts once: whoever comes back to it finds the page as he
 * left it, not at the line from which he began.
 */
export default function CodePage({ rest: [path, line, who] }: { rest: string[] }) {
  const pc = usePc();
  const { unlocked, state } = useLinkState();
  return <Screen fill>{unlocked ? <Opened key={pc.name} pc={pc.name} path={path} line={line} root={who === 'root'} /> : <Locked pc={pc.name} waits={state === 'connecting' || state === 'offline'} />}</Screen>;
}

/** Texts and drafts stand behind the unlock. They stay in memory, so nothing that he typed is lost by a lock. */
function Locked({ pc, waits }: { pc: string; waits: boolean }) {
  useTopic('code_files', { paths: [] });                // it needs the unlock, so the core asks for it by itself
  return waits ? <Loading shape="block" /> : <ErrorState error={new VpcError('locked', `${pc} is locked.`)} />;
}

function Opened({ pc, path, line, root }: { pc: string; path?: string; line?: string; root: boolean }) {
  const desk = useDesk(pc);
  useEffect(() => {
    if (!path || history.state?.codeSeen === path) return;
    history.replaceState({ ...history.state, codeSeen: path }, '');
    desk.arrive(path, { root, place: placeIn(line ?? '') ?? undefined }).catch(() => {});            // locked in this very moment: the page shows that itself
  }, [desk, path, line, root]);
  // A draft can bring back a tab that this device had forgotten, so the drafts are asked first.
  useEffect(() => { void desk.ready.then(() => { if (desk.active?.phase === 'waiting') void desk.read(desk.active); }); }, [desk]);
  return <Workbench desk={desk} />;
}
