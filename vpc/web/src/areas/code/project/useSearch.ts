import { useEffect, useRef } from 'react';
import { useAct, useLink, useTopic, type Job } from '../../../core/index.ts';
import type { Hit, Query } from '../types/code.ts';
import { Bell, useBell } from '../work/bell.ts';
import type { Desk } from '../work/desk.ts';
import { asError } from '../work/error.ts';

/** What he looked for last in a project, and what was found: it stays when he opens a place, and when the sheet closes. */
export type Found = {
  /** What stands in the fields, and what the found places are of: he may be typing the next word already. */
  query: Query; asked: Query;
  /** `known`: the PC has named the job in its list, so once it is missing there it is over. */
  job: string | null; known: boolean; running: boolean; rows: Hit[]; says: string; error: string;
  /** How far down he is in the list. */
  top: { px: number };
};
const NOTHING: Query = { q: '', case: false, word: false, regex: false, only: '' };
const EMPTY: Found = { query: NOTHING, asked: NOTHING, job: null, known: false, running: false, rows: [], says: '', error: '', top: { px: 0 } };
const found = new Map<string, Found>();
const bell = new Bell();
export const forgetSearches = (): void => found.clear();

export type Search = Found & { change: (patch: Partial<Query>) => void; start: (patch?: Partial<Query>) => void; stop: () => void };

export function useSearch(desk: Desk, root: string): Search {
  useBell(bell);
  const act = useAct();
  const link = useLink();
  const key = `${desk.pc} ${root}`;
  const now = found.get(key) ?? EMPTY;
  const put = (patch: Partial<Found>) => { found.set(key, { ...(found.get(key) ?? EMPTY), ...patch }); bell.ring(); };
  const { data, stale } = useTopic<{ rows: (Job & { rows?: Hit[] })[] }>('jobs', {}, { pause: !now.job });
  const job = now.job ? data?.rows.find(({ id }) => id === now.job) : undefined;
  const lost = Boolean(now.job && now.known && data && !stale && !job);                // the PC, or its service, was started anew
  const round = useRef(0);

  useEffect(() => {
    if (!job) return;
    const running = job.state === 'running';
    const rows = job.rows?.length || running ? job.rows ?? [] : now.rows;             // the PC forgets the rows of older jobs
    put({ rows, running, known: true, says: running ? '' : job.state === 'cancelled' ? 'Stopped' : job.line ?? '', error: job.state === 'failed' ? job.line ?? 'It did not work.' : '', ...(running ? {} : { job: null }) });
  }, [job]);
  useEffect(() => { if (lost) put({ job: null, running: false, says: 'Stopped' }); }, [lost]);

  // The search is the page's own, so a new one ends it without a question. The registry's question is for jobs that he sees elsewhere.
  const end = (id: string | null) => { if (id) void link?.request('job.cancel', { id }).catch(() => {}); };
  const start = async (patch: Partial<Query> = {}) => {
    const query = { ...now.query, ...patch };
    round.current += 1;
    const mine = round.current;
    end(now.job);
    put({ query, asked: query, job: null, known: false, rows: [], says: '', error: '', running: Boolean(query.q), top: { px: 0 } });
    if (!query.q) return;
    try {
      const { q, case: capitals, word, regex } = query;
      const { job: id } = await act('code.search', { root, q, case: capitals, word, regex, only: query.only.split(',').map((part) => part.trim()).filter(Boolean).slice(0, 10) }, { quiet: true });
      if (mine === round.current) put({ job: id }); else end(id);
    } catch (failed) { if (mine === round.current) put({ running: false, error: asError(failed).msg || `${desk.pc} did not answer.` }); }
  };
  return {
    ...now, change: (patch) => put({ query: { ...now.query, ...patch } }), start: (patch) => void start(patch),
    stop: () => { round.current += 1; end(now.job); put({ job: null, running: false, says: 'Stopped' }); },
  };
}
