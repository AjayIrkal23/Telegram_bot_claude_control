import { useEffect, useMemo, useState } from 'react';
import type { VpcError } from '../../../../core/index.ts';
import { getLinks } from '../lib/core.ts';
import type { Lists } from '../lib/goes.ts';
import type { Row } from '../types.ts';

/** What every PC that this page reaches has noted. A locked one says nothing and no sheet opens for it. `live`: only what is under way. */
export function useLists(live: boolean): { lists: Lists; errors: Map<string, VpcError> } {
  const [round, draw] = useState(0);
  const topics = useMemo(() => getLinks().map((link) => ({ pc: link.pc.name, topic: link.topic('transfers', live ? { live: true } : {}) })), [live]);
  useEffect(() => {
    const ends = topics.map(({ topic }) => topic.subscribe(() => draw((n) => n + 1)));
    draw((n) => n + 1);
    return () => ends.forEach((end) => end());
  }, [topics]);
  return useMemo(() => {
    const [lists, errors]: [Lists, Map<string, VpcError>] = [new Map(), new Map()];
    for (const { pc, topic } of topics) {
      const now = topic.get();
      lists.set(pc, (now.data as { rows: Row[] } | null)?.rows ?? null);
      if (now.error) errors.set(pc, now.error);
    }
    return { lists, errors };
  // `round` stands for what the topics say now.
  }, [topics, round]);
}
