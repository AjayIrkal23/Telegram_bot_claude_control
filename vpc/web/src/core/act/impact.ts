import { formatDuration } from '../lib/format.ts';
import type { Link } from '../types/link.ts';
import type { Question } from './texts.ts';

export type Impact = { vars?: Record<string, string>; lines?: Question['lines'] };

const ENDS_ALL = new Set(['power.logout', 'power.reboot', 'power.off']);

/** Before Log out, Restart and Power off the sheet lists who is logged in and what others depend on (`power.impact`). */
export async function impact(link: Link, id: string): Promise<Impact> {
  if (!ENDS_ALL.has(id)) return {};
  try {
    const { running, users } = await link.request('power.impact', {}) as {
      running: { name: string; why: string }[]; users: { user: string; idle_s: number | null }[];
    };
    return {
      vars: { stops: running.length ? `These programs stop: ${running.map(({ name }) => name).join(', ')}.` : 'No program that others depend on stops.' },
      lines: [
        ...users.map(({ user, idle_s }) => ({ name: user, note: `logged in${idle_s && idle_s > 60 ? `, idle for ${formatDuration(idle_s)}` : ''}` })),
        ...running.map(({ name, why }) => ({ name, note: why })),
      ],
    };
  } catch {
    return { vars: { stops: `${link.pc.name} did not say which programs stop.` } };      // not knowing must not hide the question
  }
}
