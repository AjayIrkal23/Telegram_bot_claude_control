import { useEffect, useState } from 'react';
import { Button, ErrorState, Sheet, useAct, usePc, type VpcError } from '../../core/index.ts';
import { AptWorks } from './AptWorks.tsx';
import { changeCount, SimulationLists } from './SimulationLists.tsx';
import css from './system.module.css';
import type { Simulation } from './types.ts';
import { heavyWarning } from './words.ts';

/**
 * Before an upgrade: what it would do, and no button when the PC refuses it. `names` undefined: everything. What was tried out is
 * what the button upgrades, so whoever opens this keeps `names` as they were then.
 */
export function SimulateSheet({ names, onClose }: { names?: string[]; onClose: () => void }) {
  const pc = usePc();
  const act = useAct();
  const [found, setFound] = useState<Simulation | null>(null);
  const [failed, setFailed] = useState<VpcError | null>(null);
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    let mine = true;
    setFailed(null);
    act('pkg.simulate', names ? { op: 'upgrade', names } : { op: 'upgrade' }, { quiet: true }).then(
      (data: Simulation) => mine && setFound(data), (error: VpcError) => mine && setFailed(error));
    return () => { mine = false; };
  }, [turn]);

  const count = found ? found.install.length + found.upgrade.length : 0;
  const packages = `${count} ${count === 1 ? 'package' : 'packages'}`;
  const warning = found && pc.shared ? heavyWarning([...found.upgrade, ...found.install]) : null;
  const upgrade = async () => {
    await act('pkg.apt.upgrade', names ? { names } : {}, { vars: { n: packages, warning: warning ?? '' } });
    onClose();
  };
  return (
    <Sheet open onClose={onClose} title="What the upgrade does" pc={pc.name} wide
      actions={found && !found.refused && count > 0 ? <Button kind="danger" wide onClick={upgrade}>Upgrade {packages}</Button> : undefined}>
      {!found && !failed && <AptWorks>{`${pc.name} tries the upgrade out first. This can take half a minute.`}</AptWorks>}
      {failed && <ErrorState error={failed} onRetry={() => setTurn(turn + 1)} />}
      {found?.refused && <p className={css.why}>{found.refused}</p>}
      {warning && <p className={css.why}>{warning}</p>}
      {found && <SimulationLists found={found} />}
      {found && !found.refused && changeCount(found) === 0 && <p className={css.why}>Nothing would change.</p>}
    </Sheet>
  );
}
