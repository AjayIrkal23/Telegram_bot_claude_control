/**
 * Runs in the page (fit.mjs) and names what breaks the rules of ui-shell.md 2.1: something cut off or covered, a page that scrolls
 * sideways, a target under 44 px (28 px for a mouse, DESIGN-APP.md 5), a field that the keyboard hides. Two marks tell what is wanted: `data-cut`
 * (may be shortened with "…", the whole text is one tap away) and `data-sideways` (wide by nature: a terminal, a log, a table).
 */
export function misfits(keyboard) {
  const FINGER = matchMedia('(pointer: coarse)').matches ? 43.5 : 27.5;
  const found = new Set();
  const [vw, vh] = [document.documentElement.clientWidth, window.innerHeight];
  const root = [...document.querySelectorAll('dialog[open]')].at(-1) ?? document.body;      // what lies behind a sheet cannot be used
  const named = (el) => {
    const text = (el.innerText || el.getAttribute('aria-label') || el.getAttribute('placeholder') || '').replace(/\s+/g, ' ').trim().slice(0, 36);
    const kind = String(el.className?.baseVal ?? el.className).split(' ')[0].replace(/^_|_\w+_\d+$/g, '');
    return `${el.tagName.toLowerCase()}${kind ? `.${kind}` : ''}${text ? ` "${text}"` : ''}`;
  };
  const say = (el, what) => found.add(`${named(el)} ${what}`);
  const CONTROL = 'a[href], button, input:not([type=hidden]), select, textarea, summary, [role=button], [role=switch], [role=tab], [role=slider]';
  const all = [...root.querySelectorAll('*')].filter((el) => {
    const { width, height } = el.getBoundingClientRect();
    // `.vh` is for a screen reader alone (styles/index.css).
    return width > 1 && height > 1 && el.checkVisibility({ visibilityProperty: true, opacityProperty: true }) && !el.closest('svg svg, svg > *, .vh');
  });
  const speaks = (el) => [...el.childNodes].some((node) => node.nodeType === 3 && node.textContent.trim());

  if (keyboard) {
    const field = document.activeElement;
    const buttons = [...(field.closest('form')?.querySelectorAll('button') ?? [])];
    for (const el of [field, ...buttons.slice(-1)]) {
      const { top, bottom } = el.getBoundingClientRect();
      if (top < -1 || bottom > vh + 1) say(el, 'is hidden by the keyboard');
    }
  }

  for (const el of all) {
    const style = getComputedStyle(el);
    const box = el.getBoundingClientRect();
    if (!el.matches('input, textarea, select, svg')) {
      const [wide, high] = [el.scrollWidth - el.clientWidth, el.scrollHeight - el.clientHeight];
      if (/auto|scroll/.test(style.overflowX) && wide > 1 && !el.closest('[data-sideways]')) say(el, `scrolls sideways by ${wide} px`);
      if (/hidden|clip/.test(style.overflowX) && wide > 1 && !el.closest('[data-cut], [data-sideways]')) say(el, `is cut off by ${wide} px`);
      if (style.overflowX === 'visible' && !style.display.startsWith('inline') && wide > 1 && speaks(el)) say(el, `runs out of its place by ${wide} px`);
      // Letters may reach a pixel or two out of a line that stands close.
      if (/hidden|clip/.test(style.overflowY) && high > 3 && !el.closest('[data-cut]')) say(el, `is cut off below by ${high} px`);
    }
    const control = el.matches(CONTROL);
    if (!control && !speaks(el)) continue;
    if ((box.right > vw + 1 || box.left < -1) && !el.closest('[data-sideways]')) say(el, 'stands outside the window');
    if (control) {
      const inText = el.matches('a') && style.display === 'inline';
      const { width, height } = (el.matches('input') && el.closest('label') || el).getBoundingClientRect();
      // Ten letters in a row cannot be 44 px wide on a phone.
      if (!inText && (height < FINGER || (width < FINGER && !el.closest('[data-letters]')))) say(el, `is only ${Math.round(width)} x ${Math.round(height)} px`);
    }
  }
  if (document.documentElement.scrollWidth > vw + 1) found.add(`the page scrolls sideways by ${document.documentElement.scrollWidth - vw} px`);

  // Each thing brought into view has to be the thing that a finger meets there: so nothing lies over it, no bar covers the last row.
  for (const el of all) {
    if (!(speaks(el) || el.matches(CONTROL)) || getComputedStyle(el).pointerEvents === 'none' || el.closest('[data-sideways]')) continue;
    el.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'instant' });
    const box = el.getBoundingClientRect();
    const words = [...el.childNodes].find((node) => node.nodeType === 3 && node.textContent.trim());
    let { left, right, top, bottom } = box;
    if (words && !el.matches(CONTROL)) {               // the words themselves: their box may be as wide as the page
      const range = document.createRange();
      range.selectNodeContents(words);
      ({ left, right, top, bottom } = range.getClientRects()[0] ?? box);
      right = Math.min(right, box.right);
    }
    const met = document.elementFromPoint((left + right) / 2, top + Math.min(bottom - top, vh) / 2);
    if (!met) say(el, 'cannot be brought into view');
    else if (!el.contains(met) && !met.contains(el)) say(el, `is covered by ${named(met)}`);
  }
  return [...found];
}

/** Puts the cursor into the first field that is on view; false when there is none. */
export function focusField() {
  const root = [...document.querySelectorAll('dialog[open]')].at(-1) ?? document;
  const field = [...root.querySelectorAll('textarea, input:not([type=range]):not([type=checkbox]):not([type=radio]):not([type=hidden])')]
    .find((el) => !el.disabled && el.checkVisibility({ visibilityProperty: true }));
  field?.focus();
  return Boolean(field);
}
