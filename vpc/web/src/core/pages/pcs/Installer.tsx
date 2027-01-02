/** The file for the next PC, which this one offers (contracts 28.1). A PC that is his alone never takes it from a shared one. */
import { useAct } from '../../act/useAct.ts';
import { Button } from '../../kit/Button.tsx';
import { formatBytes } from '../../lib/format.ts';
import { url } from '../../net/address.ts';
import { usePc } from '../../state/hooks.ts';
import { saveFile } from '../../telegram/telegram.ts';
import type { PcsTopic } from '../../types/pcs.ts';
import css from './pcs.module.css';
import { installCommand } from './usePcs.ts';

export function Installer({ data, shared }: { data: PcsTopic; shared: boolean }) {
  const act = useAct();
  const pc = usePc();
  const { installer, me, peers } = data;
  if (!installer) return <p className={css.say}>This PC was set up without the file. Use the one you set it up with.</p>;
  if (me.shared && !shared && peers.some((peer) => !peer.shared)) {
    return <p className={css.say}>Take this file from a PC that only you use, or build it: <code>vpc/release.sh</code>.</p>;
  }
  const download = async () => {
    const { url: path, name } = await act('files.download', { items: [installer.path] }) as { url: string; name: string };
    saveFile(url(pc.name, path), name);
  };
  return (
    <div className={css.block}>
      <p className={css.say}>To install it: <code>{installCommand(installer.path)}</code></p>
      <Button onClick={download}>Download the installer</Button>
      <p className={css.note}>{formatBytes(installer.size)} · SHA-256 <span className={css.hash}>{installer.sha256}</span></p>
      {me.shared && <p className={css.note}>Everybody with {me.name}’s login could have changed this file.</p>}
    </div>
  );
}
