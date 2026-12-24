import { useEffect, useState } from 'react';
import { useAct } from '../../../core/index.ts';
import { ONE_AT_A_TIME } from '../lib/words.ts';
import type { OpenRow, Project, SessionRow } from '../types/claude.ts';
import { openRow, useDetail, useJobs, useQuery, useSessions } from './useClaude.ts';

const SHOWS_UP = 5000;          // ms until the list of jobs has the one that he has just started

/** What a start has brought, in one sentence, while its session runs. */
function brought(row: OpenRow | undefined, chat: string | null | undefined, url: string | null): string | undefined {
  if (!row || row.state === 'exited' || row.state === 'stopped') return undefined;
  if (chat && row.state === 'running' && (row.reused || row.chat !== chat)) return ONE_AT_A_TIME;
  if (!url) return 'Running, but no link yet.';
  return row.reused ? 'It was running already.' : 'Running.';
}

/** Why there is no session after a start, or since the last one. */
function failure(state: string | undefined, row: OpenRow | undefined, line: string, dead: boolean): string | undefined {
  if (state === 'cancelled') return 'The start was cancelled.';
  if (row?.state === 'exited') return 'Claude ended while it was starting.';
  if (row?.state === 'stopped') return 'It was stopped while it was starting.';
  if (state === 'failed') return line || 'Claude did not start.';
  return dead ? 'Claude has ended here.' : undefined;
}

/**
 * How Claude stands in one project, and starting it. What runs is always what the PC lists, whoever started it. The job of a start only
 * adds what the list cannot know: that one is on its way, also from another device, and how it ended.
 */
export function useStart(name: string, label: string) {
  const act = useAct();
  const query = useQuery<Project>('claude.project', { name });
  const { rows, late } = useSessions();
  const jobs = useJobs();
  const [asked, setAsked] = useState<{ job: string; chat: string | null; at: number } | null>(null);
  const [, draw] = useState(0);
  const folder = query.data?.folder;
  const row: SessionRow | undefined = rows?.find((one) => (folder ? one.folder === folder : one.label === label));
  const job = jobs.find((one) => one.kind === 'claude.open' && one.state === 'running' && openRow(one)?.name === name)
    ?? jobs.find(({ id }) => id === asked?.job);
  const last = openRow(job);
  const waits = Boolean(asked && !job && Date.now() - asked.at < SHOWS_UP);
  // The job ends a moment before the list has its session.
  const starting = job?.state === 'running' || waits || (late && !row && last?.state === 'running');
  const { detail } = useDetail(row?.key);
  const end = starting ? undefined : last;
  const url = detail?.url ?? end?.url ?? null;
  const { reload } = query;

  // A job that never shows up (the agent was started again) must not leave the page waiting.
  useEffect(() => {
    if (!waits) return undefined;
    const timer = window.setTimeout(() => draw((n) => n + 1), SHOWS_UP);
    return () => clearTimeout(timer);
  }, [waits]);
  // There may be a chat more in the list, or a newer time beside one.
  useEffect(() => { if (job && !starting) reload(); }, [job?.id, starting, reload]);

  const start = async (chat: string | null): Promise<void> => {
    const answer = await act('claude.open', chat ? { name, chat } : { name });
    setAsked({ job: answer.job, chat, at: Date.now() });
  };
  const alive = Boolean(row && !row.dead);
  return {
    query, start, starting, alive, known: rows !== null,
    /** The chat that he asked for or that another device is resuming. */
    chat: (asked ? asked.chat : last?.chat) ?? null,
    /** ms; the clock of the PC only where this page did not see the beginning. */
    since: asked && (!job || asked.job === job.id) ? asked.at : (job?.started ?? 0) * 1000,
    detail: detail && { ...detail, url },
    says: brought(end, asked?.chat, url),
    failed: alive || starting ? undefined : failure(job?.state, end, job?.line ?? '', Boolean(row?.dead)),
    /** Whether that failure is one of a start on this page, which can be tried again as it was. */
    tried: Boolean(asked),
    tail: end?.tail || detail?.tail || '',
  };
}
