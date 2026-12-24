import { tg } from '../telegram/telegram.ts';

const KEYBOARD_PX = 120;       // less than that is a bar of the browser that comes and goes

/** The field that he types into stays in view, with the button that belongs to it where both fit. */
function showField(): void {
  const field = document.activeElement;
  if (!field?.matches('input, textarea')) return;
  field.closest('form')?.scrollIntoView({ block: 'end' });
  field.scrollIntoView({ block: 'nearest' });
}

/**
 * What the phone's keyboard leaves of the screen. Android makes the page itself smaller; an iPhone lays the keyboard over it and moves
 * the page up. Then `--visible` says how high the page may be, so that what stands at its bottom stands above the keys.
 */
export function startView(): void {
  const seen = window.visualViewport;
  if (!seen) return;
  const root = document.documentElement;
  const measure = () => {
    if (seen.scale > 1.01) return;             // he enlarges the page to read it: nothing is covered
    const whole = tg?.viewportStableHeight || root.clientHeight;
    if (whole - seen.height < KEYBOARD_PX) {
      root.style.removeProperty('--visible');
      root.style.removeProperty('--safe-bottom');
    } else {
      root.style.setProperty('--visible', `${Math.round(seen.height)}px`);
      root.style.setProperty('--safe-bottom', '0px');      // the bar of the phone lies under its keyboard
      window.scrollTo(0, 0);
    }
    showField();
  };
  seen.addEventListener('resize', measure);
  measure();
}
