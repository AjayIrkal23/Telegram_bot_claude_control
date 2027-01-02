import { IconFileText } from '@tabler/icons-react';
import { Button, go, Row, Sheet, useAct, usePc, useTopic } from '../../core/index.ts';
import { Keys } from './Keys.tsx';
import { guardOf, reasons, useHas } from './protection.ts';
import { stateWord } from './ServiceList.tsx';
import type { Scope } from './ServicesPage.tsx';
import css from './system.module.css';
import { Trouble } from './Trouble.tsx';
import type { ServiceRow, Services } from './types.ts';

const LABEL: Record<string, string> = { start: 'Start', stop: 'Stop', restart: 'Restart', enable: 'Enable', disable: 'Disable', mask: 'Mask', unmask: 'Unmask' };

/** What systemd's word for the unit file means; one that is not here stands as systemd says it. */
const STARTS: Record<string, string> = {
  enabled: 'yes', disabled: 'no', static: 'only when needed', indirect: 'only when needed', masked: 'blocked', 'masked-runtime': 'blocked until a restart', '': 'not set',
};

/** The operations that make sense for a unit as it stands: `static` cannot be enabled, a masked one only unmasked. */
export function operations({ active, enabled }: ServiceRow, scope: Scope): string[] {
  const running = active === 'active' || active === 'activating' || active === 'reloading';
  const masked = enabled.startsWith('masked');                       // also `masked-runtime`
  const ops = masked ? [] : running ? ['stop', 'restart'] : ['start'];
  if (enabled === 'enabled' || enabled === 'enabled-runtime') ops.push('disable');
  if (enabled === 'disabled') ops.push('enable');
  if (scope === 'system') ops.push(masked ? 'unmask' : 'mask');
  return ops;
}

export function ServiceSheet({ first, scope, onClose }: { first: ServiceRow; scope: Scope; onClose: () => void }) {
  const pc = usePc();
  const act = useAct();
  const has = useHas();
  // Read by itself: an operation can take the unit out of the filtered list behind the sheet.
  const { data, error } = useTopic<Services>('services', { scope, q: first.unit.slice(0, 100) });
  const row = data?.rows.find((one) => one.unit === first.unit) ?? first;
  const ops = has(scope === 'user' ? 'svc.user' : 'svc.system') ? operations(row, scope) : [];
  const guards = ops.map((op) => ({ op, ...guardOf(row.protect, op, scope === 'system') }));
  // The PC has one reason for Stop and Restart where others need the service; after a restart it runs again.
  const says = (op: string, why: string) => (op === 'restart' && why === row.protect?.stop?.[1] ? `${why} The service starts again at once.` : why);

  const run = (op: string, level: string, why: string) => act(
    scope === 'user' ? 'svc.user' : level === 'danger' ? 'svc.protected' : 'svc.system', { unit: row.unit, op }, why ? { vars: { why: says(op, why) } } : undefined,
  );

  return (
    <Sheet open onClose={onClose} title={row.unit} pc={pc.name}>
      <Trouble error={error} />
      {row.desc && <p className={css.why}>{row.desc}</p>}
      <Row title="State" value={stateWord(row)} />
      <Row title="Starts with the PC" value={STARTS[row.enabled] ?? row.enabled} />
      {reasons(guards).map(({ why, ops: against }) => <Row key={why} title={against.map((op) => LABEL[op]).join(', ')} note={why} />)}
      <Keys>
        {guards.map(({ op, level, why }) => (
          <Button key={op} kind={level === 'danger' ? 'danger' : 'soft'} disabled={level === 'refuse'} onClick={() => run(op, level, why)}>{LABEL[op]}</Button>
        ))}
        <Button icon={IconFileText} onClick={() => go([pc.name, 'settings', 'logs', ...(scope === 'user' ? ['user'] : []), row.unit])}>Logs</Button>
      </Keys>
    </Sheet>
  );
}
