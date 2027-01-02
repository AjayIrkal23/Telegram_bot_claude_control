import { onVisible } from '../../core/state/visible.ts';

const IDLE_MS = 14 * 60_000;          // the PC ends it a minute later
const HERE_MS = 60_000;
const TOUCHES = ['pointerdown', 'keydown', 'wheel', 'touchmove'] as const;      // as `useActivity` of core/state/hooks.ts

export type CareEvents = {
  /** Says `here`; false when there is no line to say it on. */
  here(): boolean;
  idle(on: boolean): void;
  hidden(): void;
  back(): void;
};

/** What goes on around a conversation: his touches and the question "Still there?", the lit screen, and the app going away. */
export function takeCare(on: CareEvents): { said(): void; end(): void } {
  let saidAt = -Infinity;
  let unsaid = false;
  let asking = false;
  let timer = 0;
  let turn = 0;
  let lock: WakeLockSentinel | null = null;

  // Counted from the last `here`, as the PC counts, and not from a touch that was not said.
  const arm = () => {
    clearTimeout(timer);
    timer = window.setTimeout(() => { asking = true; on.idle(true); }, IDLE_MS);
  };
  const say = () => { unsaid = !on.here(); };
  const touched = () => {
    if (asking) { asking = false; on.idle(false); }
    if (Date.now() - saidAt < HERE_MS) return;
    saidAt = Date.now();
    say();
    arm();
  };
  const letGo = () => {
    turn += 1;
    void lock?.release().catch(() => {});
    lock = null;
  };
  /** A lock of its own: the browser takes it back whenever the page is hidden. */
  const awake = () => {
    letGo();
    const mine = turn;
    navigator.wakeLock?.request('screen').then((next) => { if (mine === turn) lock = next; else void next.release(); }, () => {});
  };

  TOUCHES.forEach((event) => window.addEventListener(event, touched, { capture: true, passive: true }));
  const unwatch = onVisible((visible) => {
    if (!visible) { on.hidden(); return; }
    awake();
    on.back();
  });
  arm();
  awake();

  return {
    said: () => { if (unsaid) say(); },
    end: () => {
      clearTimeout(timer);
      letGo();
      unwatch();
      TOUCHES.forEach((event) => window.removeEventListener(event, touched, { capture: true }));
    },
  };
}
