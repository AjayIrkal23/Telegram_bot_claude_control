import { IconTrash } from '@tabler/icons-react';
import { Button, Row, Section, Toggle, useAct, usePc, useSession } from '../../core/index.ts';
import { Unread } from '../overview/Unread.tsx';
import { useAsked } from '../overview/useAsked.ts';
import { Failed, NetPage, useHas, useUntil } from './common.tsx';
import css from './net.module.css';
import type { Net, Saved, SavedList } from './types.ts';
import { VpnImport } from './VpnImport.tsx';

export function VpnPage() {
  return <NetPage title="VPN" nm>{(net) => <Vpn net={net} />}</NetPage>;
}

const sentence = (word: string): string => word.charAt(0).toUpperCase() + word.slice(1);

function Vpn({ net }: { net: Net }) {
  const act = useAct();
  const pc = usePc();
  const { caps } = useSession();
  const has = useHas();
  const { data, error, again } = useAsked<SavedList>('net_saved');
  const rows = data?.rows.filter((row) => row.type === 'vpn' || row.type === 'wireguard') ?? [];
  const warp = Boolean(caps.warp) && has('net.warp');
  const untilNet = useUntil(net);
  const untilSaved = useUntil(rows);
  const turnWarp = async (on: boolean) => {
    await act('net.warp', { on });
    await untilNet((now) => (now.warp === 'connected') === on);
  };
  const turn = async (row: Saved, on: boolean) => {
    await act(on ? 'net.vpn.up' : 'net.vpn.down', { uuid: row.uuid }, { vars: { name: row.name } });
    await untilSaved((now) => now.some((one) => one.uuid === row.uuid && one.active) === on);
  };
  const remove = async (row: Saved) => {
    await act('net.vpn.delete', { uuid: row.uuid }, { vars: { name: row.name } });
    await untilSaved((now) => !now.some((one) => one.uuid === row.uuid));
  };
  return (
    <>
      {warp && (
        <Section>
          <Row title="Cloudflare WARP" note={net.warp ? sentence(net.warp) : 'Not known'}
            end={<Toggle label="Cloudflare WARP" checked={net.warp === 'connected'} onChange={turnWarp} />} />
        </Section>
      )}
      <div className={warp ? css.block : undefined}>
        {!data && <Unread error={error} again={again} part />}
        {data && <Failed error={error} again={again} />}
        {data && (
          <Section title="Profiles">
            {rows.map((row) => (
              <Row key={row.uuid} title={row.name} note={[row.type === 'wireguard' ? 'WireGuard' : 'VPN', row.active ? 'connected' : 'off'].join(' · ')}
                end={(
                  <>
                    {!row.active && has('net.vpn.delete') && <Button kind="plain" icon={IconTrash} label={`Delete ${row.name}`} onClick={() => remove(row)} />}
                    {has('net.vpn.up') && <Toggle label={`VPN ${row.name}`} checked={row.active} onChange={(on) => turn(row, on)} />}
                  </>
                )} />
            ))}
            {!rows.length && <p className={css.pad}>{pc.name} has no VPN. Add one from its file.</p>}
          </Section>
        )}
      </div>
      {has('net.vpn.import') && <VpnImport />}
    </>
  );
}
