import { useRef } from 'react';
import { Choice, Section, useSession, useTopic } from '../../core/index.ts';
import type { TalkDevice, TalkTopic } from '../talk/types.ts';
import { useHas } from './common.tsx';
import css from './dev.module.css';
import { useSet } from './useSet.ts';

/** Which microphone and speaker a conversation takes. The default devices of the PC stay as they are. */
export function TalkDevices() {
  const { caps } = useSession();
  const has = useHas();
  return caps.talk && has('talk.devices') ? <Choices /> : null;
}

function Choices() {
  const act = useSet('talk');
  const { data } = useTopic<TalkTopic>('talk');
  // A pair on its way counts before the topic's: both go each time, and one built from the old pair would take the first choice back.
  const sent = useRef<TalkTopic['chosen'] | null>(null);
  if (!data?.mics.length || !data.speakers.length) return null;
  const { chosen, auto } = data;
  const send = async (change: Partial<TalkTopic['chosen']>) => {
    const next = { ...(sent.current ?? chosen), ...change };
    sent.current = next;
    try {
      // A missing argument means "by itself", so the other choice goes along, or it would be dropped.
      await act('talk.devices', { ...(next.mic ? { mic: next.mic } : {}), ...(next.speaker ? { speaker: next.speaker } : {}) });
    } finally {
      // `act` ends when the PC has looked again, or has refused: from then on the topic counts, also for what another device chose.
      if (sent.current === next) sent.current = null;
    }
  };
  return (
    <div className={css.block}>
      <Section title="Talking">
        <Choice label="Microphone for talking" value={chosen.mic} options={options(data.mics, auto.mic, chosen.mic)} onChange={(mic) => send({ mic })} />
        <Choice label="Speaker for talking" value={chosen.speaker} options={options(data.speakers, auto.speaker, chosen.speaker)} onChange={(speaker) => send({ speaker })} />
      </Section>
    </div>
  );
}

function options(list: TalkDevice[], auto: string | null, chosen: string | null): { v: string | null; label: string }[] {
  // The saved one may be unplugged for the moment: without a row of its own the page would show its address.
  const away = chosen && !list.some(({ ref }) => ref === chosen) ? [{ v: chosen, label: 'Not plugged in' }] : [];
  return [{ v: null, label: `By itself (${auto})` }, ...list.map(({ ref, name }) => ({ v: ref, label: name })), ...away];
}
