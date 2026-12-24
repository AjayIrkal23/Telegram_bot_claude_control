import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useAct, usePc, useSession, useSystem, type VpcError } from '../../../core/index.ts';
import { itemsOf, keyOf, one } from '../lib/refs.ts';
import type { Item, Listing, Look, Ref } from '../types/files.ts';

export type Verb = 'list' | 'stat' | 'read' | 'write' | 'mkdir' | 'rename' | 'copy' | 'move' | 'delete' | 'chmod' | 'search' | 'du' | 'upload' | 'download';
export type FilesAct = (verb: Verb, args: object, opts?: { vars?: Record<string, string>; quiet?: boolean }) => Promise<any>;

/** The same actions as himself (`files.*`) and as root (`rfiles.*`): one page draws both. */
export function useFilesAct(root: boolean): FilesAct {
  const act = useAct();
  return useCallback((verb, args, opts) => act(`${root ? 'rfiles' : 'files'}.${verb}`, args, opts), [act, root]);
}

const LOOK: Look = { sort: 'name', desc: false, hidden: false };
const place = (pc: string) => `vpc-files:${pc}`;
export function useLook(): [Look, (patch: Partial<Look>) => void] {
  const { name } = usePc();
  const [look, setLook] = useState<Look>(() => {
    try {
      const { sort, desc, hidden } = JSON.parse(localStorage.getItem(place(name)) ?? '{}');
      return { sort: ['name', 'size', 'mtime'].includes(sort) ? sort : 'name', desc: desc === true, hidden: hidden === true };
    } catch { return LOOK; }
  });
  return [look, (patch) => {
    const next = { ...look, ...patch };
    setLook(next);
    try { localStorage.setItem(place(name), JSON.stringify(next)); } catch { /* it holds until he leaves */ }
  }];
}

export type Folder = {
  /** As many places as the folder has entries; null where the page with them has not come yet. */
  items: (Item | null)[];
  listing: Listing | null; error: VpcError | null;
  /** Asks for the page on which this entry stands. */
  need(index: number): void;
  /** Reads what is on view again: something was changed. Always the folder that is on view now, also for an upload that began in another one. */
  again(): Promise<void>;
  /** Every entry, for "Select all"; null when there are more than one action takes. */
  all(): Promise<Item[] | null>;
};

/** `items` of the registry: list(path, 500). */
export const MOST = 500;

/** A folder, page by page as the PC sorts it. Of 20,000 entries only those come that he looks at. */
export function useFolder(ref: Ref | null, root: boolean, look: Look): Folder {
  const act = useFilesAct(root);
  const { path } = useSystem();
  const { unlocked, state } = useSession();
  const [pages, setPages] = useState<Map<number, Item[]>>(new Map());
  const [listing, setListing] = useState<Listing | null>(null);
  const [error, setError] = useState<VpcError | null>(null);
  const asked = useRef(new Set<number>());
  const round = useRef(0);
  const last = useRef(0);
  const key = ref ? keyOf(ref) : null;

  const read = useCallback((page: number): Promise<Listing> =>
    act('list', { ...one('path', ref!), hidden: look.hidden, sort: look.sort, desc: look.desc, page }, { quiet: true }),
  // `key` stands for `ref`.
  [act, key, look.hidden, look.sort, look.desc]);

  /** `fresh`: what was there before goes when these pages have come, so that nothing flickers. */
  const load = useCallback(async (wanted: number[], fresh = false) => {
    if (key === null) return;
    const now = round.current;
    wanted.forEach((page) => asked.current.add(page));
    try {
      const found = await Promise.all(wanted.map(read));
      if (now !== round.current) return;
      setListing(found[0]);
      setError(null);
      setPages((old) => new Map([...(fresh ? [] : old), ...found.map((one_, i) => [wanted[i], itemsOf(one_, path)] as const)]));
    } catch (failed) {
      if (now !== round.current) return;
      wanted.forEach((page) => asked.current.delete(page));
      setError(failed as VpcError);
    }
  }, [key, path, read]);

  useEffect(() => {
    round.current += 1;
    last.current = 0;
    asked.current.clear();
    setPages(new Map());
    setListing(null);
    setError(null);
  }, [load, unlocked]);

  const newest = useRef(load);
  newest.current = load;
  const again = useCallback(async () => {
    round.current += 1;
    asked.current.clear();
    // The page on view and the one before it: a window may stand across both.
    await newest.current([...new Set([Math.max(0, last.current - 1), last.current])], true);
  }, []);
  // While the line is broken he goes on seeing what he saw; afterwards it is read again.
  useEffect(() => { if (unlocked && state === 'ready') void again(); }, [again, load, unlocked, state]);
  // Claude and his own programs write in the same folders: whoever comes back sees what is there now.
  useEffect(() => {
    const back = () => { if (document.visibilityState === 'visible' && unlocked) void again(); };
    document.addEventListener('visibilitychange', back);
    return () => document.removeEventListener('visibilitychange', back);
  }, [again, unlocked]);

  const size = listing?.page_size ?? 200;
  const total = listing?.total ?? 0;
  const need = useCallback((index: number) => {
    const page = Math.floor(index / size);
    last.current = page;
    if (!asked.current.has(page)) void load([page]);
  }, [load, size]);
  const items = useMemo(() => Array.from({ length: total }, (_, i) => pages.get(Math.floor(i / size))?.[i % size] ?? null), [total, pages, size]);
  const all = useCallback(async () => {
    if (total > MOST) return null;
    const every = await Promise.all(Array.from({ length: Math.ceil(total / size) }, (_, page) => read(page)));
    return every.flatMap((one_) => itemsOf(one_, path));
  }, [total, size, read, path]);
  return { items, listing, error, need, again, all };
}
