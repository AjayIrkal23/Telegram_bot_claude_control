import css from './system.module.css';
import type { Simulation } from './types.ts';

/** What apt would install, upgrade and remove, as the PC just tried it; the removed ones stand out. */
export function SimulationLists({ found }: { found: Simulation }) {
  const lists = [['Removed', found.remove], ['Installed', found.install], ['Upgraded', found.upgrade]] as const;
  return (
    <>
      {lists.map(([title, names]) => names.length > 0 && (
        <div key={title} className={css.part} data-danger={title === 'Removed' || undefined}>
          <h3>{title} ({names.length})</h3>
          <p>{names.join(', ')}</p>
        </div>
      ))}
    </>
  );
}
