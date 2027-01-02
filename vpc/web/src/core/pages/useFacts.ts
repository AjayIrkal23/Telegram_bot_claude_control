import { useEffect, useMemo } from 'react';
import { useLink, useLinkState, usePcs, useTopicState } from '../state/hooks.ts';
import type { ClaudeSession, Facts, Live, Slow, Term, Updates } from '../types/home.ts';
import type { Link } from '../types/link.ts';
import { noteCpu, seedCpu } from './course.ts';
import { freeOf, needsOf, terminalsOf } from './needs.ts';
import { useOwnPageMissing } from './OwnPage.tsx';
import { useAudit } from './useAudit.ts';

const LOG = 8;
const NOTHING: Facts = { live: null, stale: false, at: null, free: null, needs: [], terminals: [], log: [] };

/** Everything that Home shows of the PC around it. What needs the unlock is left out before it, and nothing here asks for it. */
export function useFacts(link: Link, withLog: boolean): Facts {
  const { name } = link.pc;
  const { unlocked, caps, state } = useLinkState();
  const shut = state === 'locked' || state === 'unpaired';                // then also what was seen before is not shown any more
  const live = useTopicState('live');
  const slow = useTopicState('slow').data as Slow | null;
  const updates = useTopicState('updates').data as Updates | null;
  const identity = useTopicState('identity').data as { reboot_required?: string[] } | null;
  const services = useTopicState('services', { scope: 'system', state: 'failed', count: true }, { pause: !unlocked }).data as { failed: number } | null;
  const guard = useTopicState('guard', {}, { pause: !caps.face_guard }).data as { state: string } | null;
  const terms = useTopicState('terms', {}, { pause: !unlocked }).data as { rows: Term[] } | null;
  const claude = useTopicState('claude', {}, { pause: !unlocked || !caps.claude }).data as { rows: ClaudeSession[] } | null;
  const first = usePcs()[0].name;
  const missing = useOwnPageMissing(link);
  const { rows: log } = useAudit(LOG, withLog);
  useCpu(name);
  const figures = live.data as Live | null;
  return useMemo(() => {
    if (shut) return NOTHING;
    const root = slow?.disks.find(({ mount }) => mount === '/' || /^C:/i.test(mount)) ?? slow?.disks[0];
    return {
      live: figures, stale: live.stale, at: live.at, free: root ? freeOf(root) : null, log: log ?? [],
      needs: needsOf(name, {
        slow, live: figures, updates, reboot: identity?.reboot_required, failed: unlocked ? services?.failed : undefined, guard: guard?.state, gnome: caps.gnome !== false,
        own: missing ? { first } : null,
      }),
      terminals: unlocked ? terminalsOf(name, terms?.rows ?? [], claude?.rows ?? []) : [],
    };
  }, [name, shut, figures, live.stale, live.at, slow, updates, identity, services, guard, terms, claude, unlocked, missing, first, log, caps.gnome]);
}

/** Every reading counts for the course, also those that come between two drawings, and before them what the PC has kept. */
function useCpu(name: string): void {
  const link = useLink(name);
  useEffect(() => {
    if (!link) return undefined;
    const follow = (topic: string, take: (data: unknown) => void) => {
      const handle = link.topic(topic);
      const note = () => { const { data, stale } = handle.get(); if (data && !stale) take(data); };
      note();
      return handle.subscribe(note);
    };
    const ends = [follow('slow', (data) => seedCpu(name, (data as Slow).course)), follow('live', (data) => noteCpu(name, (data as Live).cpu.pct))];
    return () => ends.forEach((end) => end());
  }, [link, name]);
}
