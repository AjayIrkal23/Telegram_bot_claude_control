import { useState } from 'react';
import { ErrorState, Loading, Screen, usePc } from '../../core/index.ts';
import { RootSheet } from './actions/RootSheet.tsx';
import browse from './browse/browse.module.css';
import { Folder } from './browse/Folder.tsx';
import { Places } from './browse/Places.tsx';
import { usePlaces } from './hooks/usePlaces.ts';
import { refOf } from './lib/refs.ts';
import { Drives } from './places/Drives.tsx';
import { Trash } from './places/Trash.tsx';
import type { Ref } from './types/files.ts';

/**
 * `[pc, 'files']` his home folder, `… 'at', path, bytes?` a folder as himself, `… 'root', path, bytes?` as root, `… 'trash'`, `… 'drives'`. A folder keeps the
 * same first two words in the path while he walks, so the page stays and only its list changes.
 */
export default function FilesPage({ rest: [what, path, bytes] }: { rest: string[] }) {
  const pc = usePc();
  const { places, home, error, retry } = usePlaces();
  const [root, setRoot] = useState<Ref | null>(null);
  if ((what === 'at' || what === 'root') && path) return <Screen fill><Folder at={refOf(path, bytes)} root={what === 'root'} /></Screen>;
  if (what === 'trash' || what === 'drives') {
    return (
      <Screen fill>
        <div className={browse.folder}>
          {places && <Places places={places} here={what} onRoot={setRoot} />}
          {what === 'trash' ? <Trash key={pc.name} home={home} /> : <Drives />}
        </div>
        {root && <RootSheet to={root} onClose={() => setRoot(null)} />}
      </Screen>
    );
  }
  if (!home) return <Screen>{error ? <ErrorState error={error} onRetry={retry} /> : <Loading onRetry={retry} />}</Screen>;
  return <Screen fill><Folder at={{ path: home }} root={false} /></Screen>;
}
