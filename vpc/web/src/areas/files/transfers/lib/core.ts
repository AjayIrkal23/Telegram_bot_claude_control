/** What the queue takes from behind `core/index.ts`, in one place: it works without a component on view. */
import { runAct } from '../../../../core/act/runAct.tsx';
import { VpcError } from '../../../../core/net/error.ts';
import { findLink, getConfig, getLinks } from '../../../../core/state/app.ts';
import { currentPath } from '../../../../core/state/nav.ts';
import { systemOf } from '../../../../core/system.ts';
import type { SystemWords } from '../../../../core/index.ts';

export { isVisible, onVisible } from '../../../../core/state/visible.ts';
export { useAllStates } from '../../../../core/state/hooks.ts';
export { getPref } from '../../../../core/state/prefs.ts';
export { findLink, getConfig, getLinks };

/** Asks a PC without a sheet or a message: whoever asks says himself what is wrong. */
export function actOn(pc: string, id: string, args: object): Promise<any> {
  const link = findLink(pc);
  return link ? runAct(link, id, args, { quiet: true }) : Promise.reject(new VpcError('offline', `This page does not reach ${pc}.`));
}

export const pathsOf = (pc: string): SystemWords['path'] =>
  systemOf(getConfig().pcs.find(({ name }) => name === pc) ?? getConfig().pcs[0], findLink(pc)?.get()).path;

/** Whether he is looking at the live picture of a PC: it needs the line more than a file does. */
export const looksAtScreen = (): boolean => currentPath()[1] === 'screen';

/** What is over after a while: the line, a PC that is busy, one that restarts. */
const PASSES = new Set(['offline', 'timeout', 'busy']);
export const passes = (error: unknown): boolean => error instanceof VpcError && PASSES.has(error.code);
export const isLocked = (error: unknown): boolean => error instanceof VpcError && (error.code === 'locked' || error.code === 'need_pin_setup');
export const reasonOf = (error: unknown): string => (error instanceof VpcError ? String(error.extra.reason ?? error.code) : 'line');
export { VpcError };
