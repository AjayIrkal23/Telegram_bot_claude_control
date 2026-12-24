import type { Project } from '../types/code.ts';

/** How the editor stands on this device, for each PC: `localStorage` `vpc-code:<pc>`. Names and places only, never a text. */
export type Kept = {
  files: { path: string; line: number }[]; active: string | null;
  project: Project | null; recent: Project[];
  /** Width of the tree in rem, and whether it stands there. */
  tree: number; side: boolean;
  /** The terminal of the project: open, below or beside, and how much of the room it has. */
  terminal: boolean; way: 'below' | 'beside'; part: number;
  /** Size of the type in px; null: as the design has it. */
  font: number | null;
  /** Whether long lines break; null: on a phone they do. */
  wrap: boolean | null; spaces: boolean;
};

export const MOST_TABS = 12;
export const FONTS = { least: 9, most: 28 };
export const TREE = { least: 10, most: 32, usual: 16 };
export const PART = { least: 0.15, most: 0.85, usual: 0.35 };
const RECENT = 8;

const USUAL: Kept = {
  files: [], active: null, project: null, recent: [], tree: TREE.usual, side: true, terminal: false, way: 'below', part: PART.usual, font: null, wrap: null, spaces: false,
};
const place = (pc: string): string => `vpc-code:${pc}`;
const within = (value: unknown, { least, most }: { least: number; most: number }): number | null =>
  (typeof value === 'number' && value >= least && value <= most ? value : null);
const projectOf = (one: any): Project | null =>
  (typeof one?.root === 'string' && typeof one?.name === 'string' ? { root: one.root, name: one.name, git: one.git === true } : null);

/** Nothing in it is believed: another version may have written it. */
export function readKept(pc: string): Kept {
  try {
    const found = JSON.parse(localStorage.getItem(place(pc)) ?? '{}');
    const list = (value: unknown): any[] => (Array.isArray(value) ? value : []);
    return {
      files: list(found.files).filter((one) => typeof one?.path === 'string').slice(0, MOST_TABS)
        .map(({ path, line }) => ({ path, line: Number.isInteger(line) && line > 0 ? line : 1 })),
      active: typeof found.active === 'string' ? found.active : null,
      project: projectOf(found.project), recent: list(found.recent).map(projectOf).filter((one) => one !== null).slice(0, RECENT),
      tree: within(found.tree, TREE) ?? USUAL.tree, side: found.side !== false,
      terminal: found.terminal === true, way: found.way === 'beside' ? 'beside' : 'below', part: within(found.part, PART) ?? USUAL.part,
      font: within(found.font, FONTS), wrap: typeof found.wrap === 'boolean' ? found.wrap : null, spaces: found.spaces === true,
    };
  } catch { return USUAL; }
}

export function keep(pc: string, kept: Kept): void {
  try { localStorage.setItem(place(pc), JSON.stringify(kept)); } catch { /* it holds until he leaves */ }
}

export function dropKept(pc: string): void {
  try { localStorage.removeItem(place(pc)); } catch { /* then it never kept anything */ }
}

export const withRecent =(recent: Project[], project: Project): Project[] => [project, ...recent.filter(({ root }) => root !== project.root)].slice(0, RECENT);
