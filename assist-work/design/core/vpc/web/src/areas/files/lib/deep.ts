/** What this area takes from behind `core/index.ts`, in one place. */
import { getAreas } from '../../../core/state/app.ts';
import type { Ref } from '../types/files.ts';

export { replace } from '../../../core/state/nav.ts';

/** Whether the editor is part of this app (package P20). */
export const hasEditor = (): boolean => getAreas().some(({ id }) => id === 'code');

/** `[pc, 'files', 'code', path, line?]` (contracts 17); as root a last word says so, because the address has no other place for it. */
export const editorAt = (pc: string, { path }: Ref, root: boolean): string[] => [pc, 'files', 'code', path, ...(root ? ['', 'root'] : [])];
