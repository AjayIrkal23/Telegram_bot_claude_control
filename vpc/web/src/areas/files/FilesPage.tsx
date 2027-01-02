import { useState } from 'react';
import { ErrorState, Screen, usePc, useSize, useTopic, VpcError } from '../../core/index.ts';
import { Unread } from '../overview/Unread.tsx';
import { RootSheet } from './actions/RootSheet.tsx';
import browse from './browse/browse.module.css';
import { Panes } from './browse/Panes.tsx';
import { Places } from './browse/Places.tsx';
import { usePlaces } from './hooks/usePlaces.ts';
import { useShut } from './hooks/useShut.ts';
import { refOf } from './lib/refs.ts';
import { Drives } from './places/Drives.tsx';
import { PlaceHead, TrashActions } from './places/PlaceHead.tsx';
import { Trash } from './places/Trash.tsx';
import { ChatPage } from './transfers/ChatPage.tsx';
import { NamesSheet } from './transfers/Names.tsx';
import { SharePage } from './transfers/SharePage.tsx';
import { TransfersPage } from './transfers/TransfersPage.tsx';
import type { Ref } from './types/files.ts';

/**
 * `[pc, 'files']` his home folder, `… 'at', path, bytes?` a folder as himself, `… 'root', path, bytes?` as root, `… 'trash'`, `… 'drives'`. A folder keeps the
 * same first two words in the path while he walks, so the page stays and only its list changes. `… 'transfers'`, `'share'` and `'chat-files'` are the pages of
 * files on their way (contracts 17); an address or another app can open them too.
 */
export default function FilesPage({ rest }: { rest: string[] }) {
  switch (rest[0]) {
    case 'transfers': return <TransfersPage />;
    case 'share': return <SharePage />;
    case 'chat-files': return <ChatPage />;
    default: return <><Browse rest={rest} /><NamesSheet /></>;
  }
}

function Browse({ rest: [what, path, bytes] }: { rest: string[] }) {
  const pc = usePc();
  const { places, home, error, retry } = usePlaces();
  const [root, setRoot] = useState<Ref | null>(null);
  const shut = useShut();
  useTopic('transfers', undefined, { pause: !shut });       // it needs the unlock, so the core asks for it by itself
  const phone = useSize() === 'phone';
  if ((what === 'at' || what === 'root') && path) return <Screen fill><Panes at={refOf(path, bytes)} root={what === 'root'} /></Screen>;
  if (what === 'trash' || what === 'drives') {
    const name = places?.find(({ id }) => id === what)?.name ?? (what === 'trash' ? 'Trash' : 'Drives');
    const titled = phone && what === 'trash';               // else the top line of a phone would say "Files"
    return (
      <Screen fill title={titled ? name : undefined} actions={titled && <TrashActions />}>
        <div className={browse.folder}>
          <PlaceHead name={name} />
          {places && <Places places={places} here={what} onRoot={setRoot} />}
          {what === 'trash' ? <Trash key={pc.name} home={home} /> : <Drives />}
        </div>
        {root && <RootSheet to={root} onClose={() => setRoot(null)} />}
      </Screen>
    );
  }
  if (!home) return <Screen wide>{shut ? <ErrorState error={new VpcError('locked', '')} /> : <Unread error={error} again={retry} />}</Screen>;
  return <Screen fill><Panes at={{ path: home }} root={false} /></Screen>;
}
