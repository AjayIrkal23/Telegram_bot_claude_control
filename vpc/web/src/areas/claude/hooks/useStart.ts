import { useEffect, useRef, useState } from 'react';
import { useAct } from '../../../core/index.ts';
import { asVpcError } from '../lib/reach.ts';
import { ONE_AT_A_TIME } from '../lib/words.ts';
import type { OpenRow, Project, SessionRow } from '../types/claude.ts';
import { openRow, useDetail, useJobs, useQuery, useSessions, useShowsUp } from './useClaude.ts';

const NO_LINK = 'Running, but no link yet.';

/** What a start has brought, in one sentence, while its session runs. */
function brought(row: OpenRow | undefined, chat: string | null | undefined, url: string | null): string | undefined {
  if (!row || row.state === 'exited' || row.state === 'stopped') return undefined;
  if (chat && row.state === 'running' && (row.reused || row.chat !== chat)) return ONE_AT_A_TIME;
  if (!url) return NO_LINK;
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
 * adds what the list cannot know: that one is on its way, also from another device, and how it ended. `alone`: no other project of this PC
 * has the same `label`.
 */
export function useStart(name: string, label: string, alone: boolean) {
  const act = useAct();
  const query = useQuery<Project>('claude.project', { name });
  const { rows, late, error: unlisted, again: list } = useSessions();
  const jobs = useJobs();
  const [asked, setAsked] = useState<{ job: string; chat: string | null; at: number } | null>(null);
  const folder = query.data?.folder;
  const like: SessionRow | undefined = rows?.find((one) => (folder ? one.folder === folder : one.label === label));
  // Until the PC has said which folder this is, a session with this name may be the one of another project.
  const unsure = Boolean(like) && !folder && !alone;
  const row = unsure ? undefined : like;
  const job = jobs.find((one) => one.kind === 'claude.open' && one.state === 'running' && openRow(one)?.name === name)
    ?? jobs.find(({ id }) => id === asked?.job);
  const last = openRow(job);
  const alive = Boolean(row && !row.dead);
  const waits = useShowsUp(asked?.at, Boolean(job));
  // The session is older than the job: nothing starts, the PC only looks for its link once more.
  const looking = alive && (waits || (job?.state === 'running' && row!.since < job.started));
  // The job ends a moment before the list has its session. What the list does not have after that is not on its way.
  const listed = useRef<string | undefined>(undefined);
  const comes = late && !row && last?.state === 'running' && listed.current !== job?.id;
  const starting = !looking && (job?.state === 'running' || waits || comes);
  const { detail, error: unread, again: read } = useDetail(row?.key);
  const end = starting ? undefined : last;
  const url = detail?.url ?? end?.url ?? null;
  const { reload } = query;

  useEffect(() => { if (job && job.state !== 'running' && !late) listed.current = job.id; }, [job?.id, job?.state, late]);
  // There may be a chat more in the list, or a newer time beside one.
  useEffect(() => { if (job && !starting) reload(); }, [job?.id, starting, reload]);
  // The session that ran here has ended, whoever ended it: its chat is now one of the past chats.
  const ran = useRef(alive);
  useEffect(() => { if (ran.current && !alive) reload(); ran.current = alive; }, [alive, reload]);

  const start = async (chat: string | null): Promise<void> => {
    const answer = await act('claude.open', chat ? { name, chat } : { name }).catch((error: unknown) => {
      if (asVpcError(error).code === 'not_found') reload();               // what he tapped is not there: the list is old
      throw error;
    });
    setAsked({ job: answer.job, chat, at: Date.now() });
  };
  return {
    query, start, starting, looking, alive, unsure, known: rows !== null,
    /** Why nobody knows what runs here. */
    unlisted: rows ? null : unlisted,
    /** Why the session that is there cannot be read. */
    unread,
    /** Asks once more for the list, and for the session. */
    list, read,
    /** The chat that he asked for or that another device is resuming. */
    chat: (asked ? asked.chat : last?.chat) ?? null,
    /** ms; the clock of the PC only where this page did not see the beginning. */
    since: asked && (!job || asked.job === job.id) ? asked.at : (job?.started ?? 0) * 1000,
    detail: detail && { ...detail, url },
    says: looking && !url ? NO_LINK : brought(end, asked?.chat, url),
    failed: alive || starting ? undefined : failure(job?.state, end, job?.line ?? '', Boolean(row?.dead)),
    /** Whether that failure is one of a start on this page, which can be tried again as it was. */
    tried: Boolean(asked),
    tail: end?.tail || detail?.tail || '',
  };
}
