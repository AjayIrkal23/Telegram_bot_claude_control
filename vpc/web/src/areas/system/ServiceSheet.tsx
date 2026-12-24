import { IconFileText } from '@tabler/icons-react';
import { Button, go, Row, Sheet, useAct, usePc } from '../../core/index.ts';
import { guardOf, reasons } from './protection.ts';
import { stateWord } from './ServiceList.tsx';
import type { Scope } from './ServicesPage.tsx';
import css from './system.module.css';
import type { ServiceRow } from './types.ts';

const LABEL: Record<string, string> = { start: 'Start', stop: 'Stop', restart: 'Restart', enable: 'Enable', disable: 'Disable', mask: 'Mask', unmask: 'Unmask' };

/** The operations that make sense for a unit as it stands: `static` cannot be enabled, a masked one only unmasked. */
export function operations({ active, enabled }: ServiceRow, scope: Scope): string[] {
  const running = active === 'active' || active === 'activating' || active === 'reloading';
  const ops = enabled === 'masked' ? [] : running ? ['stop', 'restart'] : ['start'];
  if (enabled === 'enabled' || enabled === 'enabled-runtime') ops.push('disable');
  if (enabled === 'disabled') ops.push('enable');
  if (scope === 'system') ops.push(enabled === 'masked' ? 'unmask' : 'mask');
  return ops;
}

export function ServiceSheet({ row, scope, onClose }: { row: ServiceRow; scope: Scope; onClose: () => void }) {
  const pc = usePc();
  const act = useAct();
  const guards = operations(row, scope).map((op) => ({ op, ...guardOf(row.protect, op, scope === 'system') }));
  const danger = guards.some((guard) => guard.level === 'danger');

  const run = (op: string, level: string, why: string) => act(
    scope === 'user' ? 'svc.user' : level === 'danger' ? 'svc.protected' : 'svc.system', { unit: row.unit, op }, why ? { vars: { why } } : undefined,
  );

  return (
    <Sheet open onClose={onClose} title={row.unit} pc={pc.name} danger={danger}>
      {row.desc && <p className={css.why}>{row.desc}</p>}
      {reasons(guards).map((why) => <p key={why} className={css.why}>{why}</p>)}
      <Row title="State" value={stateWord(row)} />
      <Row title="Starts with the PC" value={row.enabled || 'not set'} />
      <div className={css.buttons}>
        {guards.map(({ op, level, why }) => (
          <Button key={op} kind={level === 'danger' ? 'danger' : 'soft'} disabled={level === 'refuse'} onClick={() => run(op, level, why)}>{LABEL[op]}</Button>
        ))}
        <Button icon={IconFileText} onClick={() => go([pc.name, 'settings', 'logs', ...(scope === 'user' ? ['user'] : []), row.unit])}>Logs</Button>
      </div>
    </Sheet>
  );
}
