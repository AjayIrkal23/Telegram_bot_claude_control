import type { SystemWords } from '../../../core/index.ts';

/** The word inside a sentence: "New terminal", but "New PowerShell", which is a name. */
export const noun = ({ terminal, system }: SystemWords): string => (system === 'windows' ? terminal : terminal.toLowerCase());
