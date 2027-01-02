import { go, usePc, useSession, useSystem } from '../../../core/index.ts';
import { usePane } from '../lib/pane.ts';
import type { Place, Ref } from '../types/files.ts';
import css from './head.module.css';

/** What each place needs of the PC. A PC that does not have it has no such place. */
const NEEDS: Partial<Record<Place['id'], string>> = { trash: 'files.trash_list', root: 'rfiles.list' };

/** The places of this PC in one line. `here` is the one on view, `onPick` takes a folder in place of going there: the whole disk too, but then not as root. */
export function Places({ places, here, onRoot, onPick }: {
  places: Place[]; here?: string; onRoot?: (ref: Ref) => void; onPick?: (ref: Ref) => void;
}) {
  const pc = usePc();
  const { asRoot } = useSystem();
  const { actions } = useSession();
  const { enter } = usePane();
  const shown = places.filter(({ id, path }) => (onPick ? path : actions.has(NEEDS[id] ?? 'files.list')));
  const open = ({ id, path }: Place) => {
    if (path && onPick) onPick({ path });
    else if (id === 'root') onRoot?.({ path: path! });
    else if (path) enter(pc.name, { path }, false);
    else go([pc.name, 'files', id]);
  };
  return (
    <nav className={css.places} aria-label="Places" data-sideways>
      {shown.map((place) => {
        const asked = place.id === 'root' && !onPick;
        return (
          <button key={`${place.id} ${place.path}`} type="button" aria-current={(here === (place.path ?? place.id) && !asked) || undefined} onClick={() => open(place)}>
            {asked ? `${place.name} ${asRoot.toLowerCase()}` : place.name}
          </button>
        );
      })}
    </nav>
  );
}
