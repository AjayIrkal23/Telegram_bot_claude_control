import { go, haptic, PcBadge, usePc, usePcs } from '../../../core/index.ts';
import { findLink } from '../../../core/state/app.ts';
import css from './head.module.css';

/** The sign of each other PC, in a line that takes the place of the PC's own: a tap goes to `rest` on that one. */
export function OtherPcs({ rest }: { rest: string[] }) {
  const pc = usePc();
  const others = usePcs().filter(({ name }) => name !== pc.name && findLink(name));
  return others.map((other) => (
    <button key={other.name} type="button" className={css.other} aria-label={`Switch to ${other.name}`} title={`Switch to ${other.name}`} onClick={() => { haptic('selection'); go([other.name, ...rest]); }}>
      <PcBadge pc={other} size={24} />
    </button>
  ));
}
