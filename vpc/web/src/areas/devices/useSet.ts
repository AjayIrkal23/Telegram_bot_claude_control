import { useCallback } from 'react';
import { useAct, useLink } from '../../core/index.ts';

/**
 * How long, in ms, until the PC has surely looked at these again (TOPICS in vpc/agent/areas/devices.py and talk.py). It sends
 * nothing when nothing has changed, so nobody waits longer.
 */
const LOOKS = { sound: 2000, bt: 3500, media: 3500, drives: 4500, printers: 7000, talk: 2000 };

/**
 * `useAct` for what a topic shows. The PC answers at once and reads the device again only seconds later: without waiting for that
 * a slider would jump back to its old value, and a button would offer again what has just been done (ui-settings.md: a set value
 * shows "working" until the PC confirms, then the new value). A refusal comes at once.
 */
export function useSet(topic: keyof typeof LOOKS): ReturnType<typeof useAct> {
  const act = useAct();
  const link = useLink();
  return useCallback(async (id, args, opts) => {
    const answer = await act(id, args, opts);
    const shown = link?.topic(topic);
    if (!shown) return answer;
    let [timer, leave] = [0, () => {}];
    await new Promise<void>((done) => {
      timer = window.setTimeout(done, LOOKS[topic]);
      leave = shown.subscribe(() => { if (!shown.get().stale) done(); });
    });
    clearTimeout(timer);
    leave();
    return answer;
  }, [act, link, topic]);
}
