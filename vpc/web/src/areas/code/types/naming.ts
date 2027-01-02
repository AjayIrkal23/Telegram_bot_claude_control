import type { Over } from './page.ts';

/** The sheet that asks for a name, as it waits on the desk through a lock: with what he has typed into it. */
export type Naming = Extract<Over, { kind: 'name' }> & { typed?: string };
