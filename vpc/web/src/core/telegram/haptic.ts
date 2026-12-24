import { at, isPhone, tg } from './telegram.ts';

export type HapticKind = 'selection' | 'light' | 'medium' | 'heavy' | 'success' | 'warning' | 'error';

let on = true;
export const setHaptics = (value: boolean): void => { on = value; };

/** Never the only signal: computers and a browser give none. */
export function haptic(kind: HapticKind): void {
  if (!on || !isPhone || !at('6.1')) return;
  const feedback = tg!.HapticFeedback;
  if (kind === 'selection') feedback.selectionChanged();
  else if (kind === 'light' || kind === 'medium' || kind === 'heavy') feedback.impactOccurred(kind);
  else feedback.notificationOccurred(kind);
}
