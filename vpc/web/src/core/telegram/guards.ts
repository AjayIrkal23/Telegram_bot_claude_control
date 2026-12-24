import { at, tg } from './telegram.ts';

let count = 0;

/**
 * Telegram closes the app when a finger drags down. Not while one drags a slider or stands on the live screen or a terminal: until
 * the returned function is called.
 */
export function holdSwipes(): () => void {
  if (count++ === 0 && at('7.7')) tg!.disableVerticalSwipes();
  let held = true;
  return () => {
    if (!held) return;
    held = false;
    if (--count === 0 && at('7.7')) tg!.enableVerticalSwipes();
  };
}
