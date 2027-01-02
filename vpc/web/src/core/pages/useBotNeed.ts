/** A bot that Telegram refuses, or that another program answers for, cannot say so in the chat: Home does (contracts 26.7). */
import { getConfig } from '../state/app.ts';
import { useLinkState, useTopicState } from '../state/hooks.ts';
import type { Need } from '../types/home.ts';
import type { PcsTopic } from '../types/pcs.ts';

const TEXT = { token: 'Telegram refuses your bot', foreign: 'Another program uses your bot', webhook: 'Another service takes your bot' } as const;

export function useBotNeed(): Need[] {
  const { pc } = getConfig();
  const { unlocked } = useLinkState(pc);                              // the topic needs the unlock, and Home asks for none
  const { data } = useTopicState('pcs', undefined, { pc, pause: !unlocked });
  const state = (data as PcsTopic | null)?.bot.state;
  if (!unlocked || !state || !(state in TEXT)) return [];
  return [{ pc, text: TEXT[state as keyof typeof TEXT], note: 'Your PCs', warn: true, path: [pc, 'settings', 'pcs'] }];
}
