import { IconFolder, IconShare2 } from '@tabler/icons-react';
import { useCallback, useEffect, useState } from 'react';
import { Button, Empty, formatBytes, Loading, PcScope, replace, requestUnlock, Row, Screen, Section, Segmented, useLink, usePc, usePcs, useSession, useSystem } from '../../../core/index.ts';
import { usePlaces } from '../hooks/usePlaces.ts';
import { brief, keyOf } from '../lib/refs.ts';
import { shortPath } from '../lib/words.ts';
import type { Ref } from '../types/files.ts';
import { dropShared, sharedFiles, type Shared } from './inbox/db.ts';
import { sendShared } from './inbox/inbox.ts';
import { getLinks, onVisible } from './lib/core.ts';
import { recent, remember } from './lib/recent.ts';
import { files, placeName } from './lib/words.ts';
import { PickFolder } from './PickFolder.tsx';
import css from './transfers.module.css';

/** Names on view; he knows what he has shared a second ago. */
const SHOWN = 4;

/** What another app has shared (`?view=share`): asks once where to. Nothing is sent before he has said it, because any page could have put something here. */
export function SharePage() {
  const own = usePc();
  const pcs = usePcs().filter(({ name }) => getLinks().some((link) => link.pc.name === name));
  const [all, setAll] = useState<Shared[] | null>(null);
  const [name, setName] = useState(() => { const last = recent().pc; return pcs.some((pc) => pc.name === last) ? last! : own.name; });
  const read = useCallback(() => sharedFiles().then((found) => setAll(found.filter(({ to }) => !to))), []);
  // Sharing once more before he has answered adds to it: he comes back to this page with it.
  useEffect(() => { void read(); window.addEventListener('focus', read); const end = onVisible((visible) => { if (visible) void read(); }); return () => { window.removeEventListener('focus', read); end(); }; }, [read]);
  if (!all) return <Screen title="Shared"><Loading count={3} /></Screen>;
  if (!all.length) {
    return (
      <Screen title="Shared">
        <Empty icon={IconShare2} text="No file has come from another app. When this device has no room left, it cannot take one: send it from Files instead."
          action={<Button kind="primary" onClick={() => replace([own.name, 'files'])}>Open Files</Button>} />
      </Screen>
    );
  }
  const size = all.reduce((sum, { file }) => sum + file.size, 0);
  const send = async (dir: Ref) => {
    remember(name, dir);
    await sendShared(all, { pc: name, dir });
    replace([name, 'files', 'transfers']);
  };
  const drop = async () => { await dropShared(all.map(({ id }) => id)); replace([own.name, 'files']); };
  return (
    <Screen title={`Send ${files(all.length)}`} actions={<Button kind="plain" onClick={drop}>Do not send</Button>}>
      <div className={css.asks}>
        <Section note={all.length > SHOWN ? `and ${all.length - SHOWN} more, ${formatBytes(size)} in all` : all.length > 1 && `${formatBytes(size)} in all`}>
          {all.slice(0, SHOWN).map((one) => <Row key={one.id} title={brief(one.name)} value={formatBytes(one.file.size)} />)}
        </Section>
        {pcs.length > 1 && <Segmented label="To which PC" value={name} onChange={setName} options={pcs.map((pc) => ({ v: pc.name, label: pc.name }))} />}
        <PcScope key={name} pc={pcs.find((pc) => pc.name === name)!} className={css.asks}><Where onSend={send} /></PcScope>
      </div>
    </Screen>
  );
}

/** Downloads, the folders into which he sent last, and every other one. */
function Where({ onSend }: { onSend: (dir: Ref) => Promise<void> }) {
  const pc = usePc();
  const link = useLink();
  const words = useSystem();
  const { unlocked, state } = useSession();
  const { places, home } = usePlaces();
  const [chosen, setChosen] = useState<Ref | null>(null);
  const [picks, setPicks] = useState(false);
  const downloads = places?.find(({ id }) => id === 'downloads')?.path;
  const known = [...(downloads ? [{ path: downloads }] : []), ...(recent().folders[pc.name] ?? []).filter(({ path }) => path !== downloads)];
  const options = chosen && !known.some((ref) => keyOf(ref) === keyOf(chosen)) ? [chosen, ...known] : known;
  const to = chosen ?? recent().folders[pc.name]?.[0] ?? known[0];
  if (!unlocked) {
    return (
      <Section>
        <Empty text={state === 'offline' ? `${pc.name} does not answer now. The files stay here for a day.` : `${pc.name} is locked.`}
          action={state !== 'offline' && link && <Button kind="primary" onClick={() => requestUnlock(link)}>{`Unlock ${pc.name}`}</Button>} />
      </Section>
    );
  }
  if (!places) return <Loading count={2} />;
  return (
    <>
      <div className={css.chips} role="group" aria-label={`Folder on ${pc.name}`}>
        {options.map((ref) => <Button key={keyOf(ref)} icon={IconFolder} pressed={Boolean(to) && keyOf(ref) === keyOf(to)} onClick={() => setChosen(ref)}>{shortPath(ref.path, home, words)}</Button>)}
        <Button kind="plain" onClick={() => setPicks(true)}>Another folder…</Button>
      </div>
      {to && <Button kind="primary" wide onClick={() => onSend(to)}>{`Send to ${placeName(pc.name, to.path)} on ${pc.name}`}</Button>}
      {picks && <PickFolder pc={pc.name} title="Where to" word="Send" onClose={() => setPicks(false)} onPick={(dir) => { setPicks(false); setChosen(dir); }} />}
    </>
  );
}
