import { useEffect, useRef, useState } from 'react';
import { useAct, useSession } from '../../../../core/index.ts';
import { isVisible, onVisible } from '../lib/core.ts';

/**
 * `until`: `null` is the PC's own "no", `undefined` that it has not said anything, and `silent` that it was asked and did not say. `folders`: where files from the
 * chat may go, besides "From Telegram".
 */
export type ChatYes = { until?: number | null; silent?: boolean; folders: string[] };
const LOOK_MS = 10_000;

/**
 * What the PC says about files and the chat, asked again and again: the time runs out, another device ends it, Lock everything and a restart do too. An answer
 * is dropped when he has changed something since the question, and what is not known is never shown as a "no".
 */
export function useChatYes(): ChatYes & { say: (patch: Partial<ChatYes>) => void } {
  const act = useAct();
  const { state, unlocked, actions, caps } = useSession();
  const [now, setNow] = useState<ChatYes>({ folders: [] });
  const said = useRef(0);
  const asks = state === 'ready' && unlocked && actions.has('chat.files') && Boolean(caps.chat);      // without a bot there is nothing to ask
  useEffect(() => {
    if (!asks) { setNow({ folders: [] }); return undefined; }
    let over = false;
    const look = async () => {
      if (!isVisible()) return;
      const before = said.current;
      const [yes, places] = await Promise.allSettled([act('chat.files', {}, { quiet: true }), act('files.places', {}, { quiet: true })]);
      if (over || before !== said.current) return;
      setNow((old) => ({
        ...(yes.status === 'fulfilled' ? { until: yes.value.until } : { silent: true }),
        folders: places.status === 'fulfilled' ? places.value.chat ?? [] : old.folders,
      }));
    };
    void look();
    const timer = window.setInterval(look, LOOK_MS);
    const stop = onVisible(() => void look());
    return () => { over = true; clearInterval(timer); stop(); };
  }, [act, asks]);
  return { ...now, say: (patch) => { said.current += 1; setNow((old) => ({ ...old, ...patch })); } };
}
