export type Level = 'L' | 'U' | 'R' | 'D';

/** One entry of the registry, as `ready` carries it: with the level and the texts of that PC (contracts 10.1). */
export type ActionMeta = {
  id: string;
  level: Level;
  by: 'A' | 'R';
  guard: '' | 'rev' | 'rev-a' | 'timed' | 'count';
  ask: '' | 'tap' | 'hold';
  ask_if: Record<string, unknown>;
  args: Record<string, string>;
  title: string;
  words: string;
  panel: string;
  needs: string[];
  before: string;
  after: string;
  log: boolean;
  job: boolean;
};

export type RowKind = 'toggle' | 'choice' | 'slider' | 'number' | 'text' | 'list' | 'action' | 'info';

/** A row of `settings.list` (contracts 10.5). */
export type SettingRow = {
  id: string; label: string; kind: RowKind; value: unknown;
  options?: { v: unknown; label: string }[];
  min?: number; max?: number; step?: number; unit?: string; hint?: string;
  rev?: boolean; tap?: boolean; absent?: string;
  act?: { id: string; arg: string; args?: Record<string, unknown> };
  /** There is nothing to go back to: the row offers no reset. */
  default?: false;
};
export type SettingIndexEntry = { id: string; label: string; panel: string; words: string };
