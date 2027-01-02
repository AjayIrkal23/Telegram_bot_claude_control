import { useEffect, useRef, useState } from 'react';
import { useTopic } from '../../core/index.ts';

/**
 * A topic that can be asked for once more after its reading went wrong. Until then it is the same one that the other pages read.
 * The last values stay on view, greyed, until the new ones come; those of a locked PC do not. `again` answers when the PC has
 * answered, so that the button works until then.
 */
export function useAsked<T>(topic: string, args?: object, opts?: { pause?: boolean }) {
  const [turn, setTurn] = useState(0);
  const now = useTopic<T>(topic, turn ? { ...args, turn } : args, opts);
  const key = `${topic} ${JSON.stringify(args ?? {})}`;
  const [kept, setKept] = useState({ key, data: now.data });
  if (now.data !== null && (now.data !== kept.data || key !== kept.key)) setKept({ key, data: now.data });
  const old = kept.key === key && now.error?.code !== 'locked' ? kept.data : null;
  const done = useRef<(() => void) | null>(null);
  const answered = now.data !== null || now.error !== null;
  useEffect(() => { if (answered) done.current?.(); }, [turn, answered]);
  const again = () => new Promise<void>((resolve) => { done.current = resolve; setTurn(turn + 1); });
  return { ...now, data: now.data ?? old, again };
}
