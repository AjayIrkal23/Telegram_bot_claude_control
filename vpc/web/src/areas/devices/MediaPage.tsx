import { IconPlayerPause, IconPlayerPlay, IconPlayerSkipBack, IconPlayerSkipForward, IconPlayerStop } from '@tabler/icons-react';
import { Button, Empty, Section, SliderRow, useAct } from '../../core/index.ts';
import { DevicePage, useHas } from './common.tsx';
import css from './dev.module.css';
import type { Player } from './types.ts';

export function MediaPage() {
  return (
    <DevicePage<{ players: Player[] }> title="Media" topic="media">
      {(data) => (data.players.length
        ? data.players.map((player) => <PlayerCard key={player.player} player={player} />)
        : <Empty text="Nothing is playing. A player shows here while it runs." />)}
    </DevicePage>
  );
}

const clock = (ms: number): string => `${Math.floor(ms / 60_000)}:${String(Math.floor((ms % 60_000) / 1000)).padStart(2, '0')}`;

function PlayerCard({ player }: { player: Player }) {
  const act = useAct();
  const has = useHas();
  const send = (op: string, value?: number) => act('media.do', { player: player.player, op, ...(value === undefined ? {} : { value }) });
  const playing = player.status === 'Playing';
  return (
    <div className={css.block}>
      <Section title={player.name}>
        <p className={css.pad}><b>{player.title || 'No title'}</b>{player.artist ? ` · ${player.artist}` : ''}</p>
        {has('media.do') && (
          <>
            {player.length_ms > 0 && (
              <SliderRow label="Position" value={Math.min(player.position_ms, player.length_ms)} min={0} max={player.length_ms} step={1000}
                format={(v) => `${clock(v)} / ${clock(player.length_ms)}`} disabled={!player.can.seek} onChange={(v) => send('seek', v)} />
            )}
            <div className={css.buttons}>
              <Button icon={IconPlayerSkipBack} label="Previous" disabled={!player.can.previous} onClick={() => send('previous')} />
              <Button kind="primary" icon={playing ? IconPlayerPause : IconPlayerPlay} label={playing ? 'Pause' : 'Play'} disabled={playing && !player.can.pause} onClick={() => send('playpause')} />
              <Button icon={IconPlayerStop} label="Stop" onClick={() => send('stop')} />
              <Button icon={IconPlayerSkipForward} label="Next" disabled={!player.can.next} onClick={() => send('next')} />
            </div>
            {typeof player.volume === 'number' && (
              <SliderRow label="Volume" value={Math.round(player.volume * 100)} min={0} max={100} format={(v) => `${v} %`} onChange={(v) => send('volume', v / 100)} />
            )}
          </>
        )}
      </Section>
    </div>
  );
}
