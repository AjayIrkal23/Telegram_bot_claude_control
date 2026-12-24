import { usePicture } from '../state/picture.ts';
import type { Pc } from '../types/pc.ts';
import { PcBadge } from './PcBadge.tsx';
import css from './picture.module.css';

/** What the PC showed last, or its sign as long as this page has not seen its screen. `small`: beside a question. */
export function PcPicture({ pc, small }: { pc: Pc; small?: boolean }) {
  const url = usePicture(pc.name);
  return (
    <span className={css.picture} data-small={small || undefined} data-pic="home">
      {url ? <img src={url} alt="" /> : <PcBadge pc={pc} size={small ? 20 : 40} />}
    </span>
  );
}
