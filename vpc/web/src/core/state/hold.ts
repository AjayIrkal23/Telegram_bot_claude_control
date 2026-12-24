import { at, inTelegram, tg } from '../telegram/telegram.ts';
import { store } from './store.ts';

/** How many things a reload would break now. */
export const holds = store(0);

const ask = (event: BeforeUnloadEvent) => event.preventDefault();

/**
 * While something runs that a reload would break (an open terminal or screen, an upload, unsaved text, a change that waits for
 * Keep): closing the page asks first, and no new version is offered. Call the answer when it is over.
 */
export function holdPage(): () => void {
  holds.set((count) => count + 1);
  if (holds.get() === 1) {
    if (at('6.2')) tg!.enableClosingConfirmation();
    if (!inTelegram) window.addEventListener('beforeunload', ask);
  }
  let held = true;
  return () => {
    if (!held) return;
    held = false;
    holds.set((count) => count - 1);
    if (holds.get() > 0) return;
    if (at('6.2')) tg!.disableClosingConfirmation();
    window.removeEventListener('beforeunload', ask);
  };
}
