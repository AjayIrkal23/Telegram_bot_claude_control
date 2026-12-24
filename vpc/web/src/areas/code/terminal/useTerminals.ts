import { useState } from 'react';
import { useAct, useSystem, useTopic } from '../../../core/index.ts';
import type { ClaudeRow, TermRow } from '../../terminal/types/term.ts';
import type { Project } from '../types/code.ts';

export type Shell = { id: string; title: string };
/** Until the picture has its size; the pane tells the right one. */
const SIZE = { cols: 80, rows: 24 };

export type Terminals = { list: Shell[] | null; now: string | null; choose: (id: string) => void; make: (folder?: string) => Promise<void>; gone: (id: string) => void };

/** The terminals that stand somewhere in the project, and Claude's sessions of it. The first look takes one that is there, or opens one. */
export function useTerminals(project: Project | null, on: boolean): Terminals {
  const act = useAct();
  const { path } = useSystem();
  const { data } = useTopic<{ rows: TermRow[] }>('terms', {}, { pause: !on });
  const { data: claude } = useTopic<{ rows: ClaudeRow[] }>('claude', {}, { pause: !on });
  const [made, setMade] = useState<Shell[]>([]);
  const [chosen, setChosen] = useState<Record<string, string>>({});
  const root = project?.root ?? '';
  const inside = (folder: string) => folder === root || folder.startsWith(path.join(root, ''));
  const own = data?.rows.filter((row) => !row.root && !row.dead && inside(row.folder)).map(({ id, title }) => ({ id, title })) ?? [];
  const sessions = claude?.rows.filter((row) => !row.dead && inside(row.folder)).map(({ key }) => ({ id: `c${key}`, title: 'Claude' })) ?? [];
  // One that he has just opened is in the PC's list only up to two seconds later, and stays here when he walks out of the project in it.
  const list = [...own, ...made.filter(({ id }) => !own.some((one) => one.id === id) && !data?.rows.some((row) => row.id === id && row.dead)), ...sessions];
  const now = list.find(({ id }) => id === chosen[root])?.id ?? list[0]?.id ?? null;
  const choose = (id: string) => setChosen((old) => ({ ...old, [root]: id }));
  const make = async (folder = root) => {
    const title = path.name(folder).slice(0, 60);
    const { id } = await act('term.new', { folder, title, ...SIZE });
    setMade((old) => [...old, { id, title }]);
    choose(id);
  };
  return { list: data ? list : null, now, choose, make, gone: (id) => setMade((old) => old.filter((one) => one.id !== id)) };
}
