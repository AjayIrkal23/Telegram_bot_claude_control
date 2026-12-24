/** Whether anybody can see the app: the browser says it for a page, Telegram also for its own window. */
type Listener = (visible: boolean) => void;

const listeners = new Set<Listener>();
let active = true;
let last = true;

export const isVisible = (): boolean => active && document.visibilityState !== 'hidden';

function check(): void {
  const now = isVisible();
  if (now === last) return;
  last = now;
  listeners.forEach((listener) => listener(now));
}

export function setActive(on: boolean): void {
  active = on;
  check();
}

export function onVisible(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

document.addEventListener('visibilitychange', check);
window.addEventListener('pageshow', check);
