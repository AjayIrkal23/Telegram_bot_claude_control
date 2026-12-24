import { IconDownload, IconFolderCode, IconHome, IconShieldHalf, IconTrash, IconUsb } from '@tabler/icons-react';
import { go, usePc, useSession, useSystem } from '../../../core/index.ts';
import { pathTo } from '../lib/refs.ts';
import type { Place, Ref } from '../types/files.ts';
import css from './browse.module.css';

const ICONS = { home: IconHome, projects: IconFolderCode, downloads: IconDownload, trash: IconTrash, drives: IconUsb, root: IconShieldHalf };
/** What each place needs of the PC. A PC that does not have it has no such place. */
const NEEDS: Partial<Record<Place['id'], string>> = { trash: 'files.trash_list', root: 'rfiles.list' };

/** The places of this PC in one line. `here` is the one on view, `onPick` takes a folder in place of going there. */
export function Places({ places, here, onRoot, onPick }: {
  places: Place[]; here?: string; onRoot?: (ref: Ref) => void; onPick?: (ref: Ref) => void;
}) {
  const pc = usePc();
  const { asRoot } = useSystem();
  const { actions } = useSession();
  const shown = places.filter(({ id, path }) => (onPick ? path && id !== 'root' : actions.has(NEEDS[id] ?? 'files.list')));
  const open = ({ id, path }: Place) => {
    if (id === 'root') onRoot?.({ path: path! });
    else if (path && onPick) onPick({ path });
    else go(path ? pathTo(pc.name, { path }, false) : [pc.name, 'files', id]);
  };
  return (
    <nav className={css.places} aria-label="Places" data-sideways>
      {shown.map((place) => {
        const Icon = ICONS[place.id] ?? IconHome;
        const current = here === (place.path ?? place.id) && place.id !== 'root';
        return (
          <button key={`${place.id} ${place.path}`} type="button" aria-current={current || undefined} onClick={() => open(place)}>
            <Icon size={18} stroke={1.8} aria-hidden="true" />{place.id === 'root' ? `${place.name} ${asRoot.toLowerCase()}` : place.name}
          </button>
        );
      })}
    </nav>
  );
}
