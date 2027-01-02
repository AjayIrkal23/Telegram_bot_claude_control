import { go, useLinkState, usePc } from '../../core/index.ts';

/** Opens a page of this PC. Where the PC does not serve it there is nothing to open, so the row is no button (contracts 24). */
export function useOpen(): (to: string[]) => (() => void) | undefined {
  const pc = usePc();
  const pages = useLinkState().ready?.pages;
  return (to) => {
    const page = to[0] === 'settings' ? to[1] : to[0];
    return !pages || pages.includes(page) ? () => go([pc.name, ...to]) : undefined;
  };
}
