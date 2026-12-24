import { useEffect, useState } from 'react';
import { Button, Loading, Sheet, useAct, usePc, type VpcError } from '../../core/index.ts';
import { SimulationLists } from './SimulationLists.tsx';
import css from './system.module.css';
import type { Simulation } from './types.ts';
import { heavyWarning } from './words.ts';

/** Before an upgrade: what it would do, and no button when the PC refuses it. `names` undefined: everything. */
export function SimulateSheet({ names, onClose }: { names?: string[]; onClose: () => void }) {
  const pc = usePc();
  const act = useAct();
  const [found, setFound] = useState<Simulation | null>(null);
  const [failed, setFailed] = useState('');
  useEffect(() => {
    let mine = true;
    act('pkg.simulate', names ? { op: 'upgrade', names } : { op: 'upgrade' }, { quiet: true }).then(
      (data: Simulation) => mine && setFound(data), (error: VpcError) => mine && setFailed(error.msg));
    return () => { mine = false; };
  }, []);

  const count = found ? found.install.length + found.upgrade.length : 0;
  const warning = found && pc.shared ? heavyWarning([...found.upgrade, ...found.install]) : null;
  const upgrade = async () => {
    await act('pkg.apt.upgrade', names ? { names } : {}, { vars: { n: String(count), warning: warning ?? '' } });
    onClose();
  };
  return (
    <Sheet open onClose={onClose} title="What the upgrade does" pc={pc.name} danger wide
      actions={found && !found.refused && count > 0 ? <Button kind="danger" wide onClick={upgrade}>Upgrade {count} packages</Button> : undefined}>
      {!found && !failed && <Loading />}
      {failed && <p className={css.why}>{failed}</p>}
      {found?.refused && <p className={css.why}>{found.refused}</p>}
      {warning && <p className={css.why}>{warning}</p>}
      {found && <SimulationLists found={found} />}
      {found && !found.refused && count === 0 && <p className={css.why}>Nothing would change.</p>}
    </Sheet>
  );
}
