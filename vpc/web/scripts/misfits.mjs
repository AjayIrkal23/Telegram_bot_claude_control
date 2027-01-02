/**
 * Runs in the page (fit.mjs) and names what breaks the rules of ui-shell.md 2.1: something cut off, covered or under a notch, a page
 * that scrolls sideways, a target under 44 px (28 px for a mouse, DESIGN-APP.md 5), a yes or a danger button under 8 px from another
 * control, a field that the keyboard hides. Three marks tell what is wanted: `data-cut` (may be shortened, ends with "…", the whole text
 * is one tap away), `data-sideways` (wide by nature: a terminal, a log, a table) and `data-word` (its parts are one word).
 */
export function misfits(keyboard) {
  const FINGER = matchMedia('(pointer: coarse)').matches ? 43.5 : 27.5;
  const found = new Set();
  const [vw, vh] = [document.documentElement.clientWidth, window.innerHeight];
  const sheet = [...document.querySelectorAll('dialog[open]')].at(-1);
  const root = sheet ?? document.body;      // what lies behind a sheet cannot be used
  const named = (el) => {
    const text = (el.innerText || el.getAttribute('aria-label') || el.getAttribute('placeholder') || '').replace(/\s+/g, ' ').trim().slice(0, 36);
    const kind = String(el.className?.baseVal ?? el.className).split(' ')[0].replace(/^_|_\w+_\d+$/g, '');
    return `${el.tagName.toLowerCase()}${kind ? `.${kind}` : ''}${text ? ` "${text}"` : ''}`;
  };
  const say = (el, what) => found.add(`${named(el)} ${what}`);
  const CONTROL = 'a[href], button, input:not([type=hidden]), select, textarea, summary, [role=button], [role=switch], [role=tab], [role=slider]';
  // `.vh` is for a screen reader alone (styles/index.css).
  const shown = [...root.querySelectorAll('*')].filter((el) => el.checkVisibility({ visibilityProperty: true, opacityProperty: true }) && !el.closest('svg svg, svg > *, .vh'));
  const has = (el) => { const { width, height } = el.getBoundingClientRect(); return width > 1 && height > 1; };
  const all = shown.filter(has);
  const words = (el) => [...el.childNodes].filter((node) => node.nodeType === 3 && node.textContent.trim());
  const speaks = (el) => words(el).length > 0;
  const moved = [...document.querySelectorAll('*')].filter((el) => el.scrollHeight > el.clientHeight || el.scrollWidth > el.clientWidth).map((el) => [el, el.scrollTop, el.scrollLeft]);
  const range = document.createRange();
  /** Where the letters of its own text stand, line by line; of a very long one the beginning and the end. */
  const lines = (el) => {
    const rects = words(el).flatMap((node) => { range.selectNodeContents(node); return [...range.getClientRects()]; }).filter(({ width, height }) => width > 1 && height > 1);
    return rects.length > 12 ? [...rects.slice(0, 6), ...rects.slice(-6)] : rects;
  };
  /** What of a place is left by the boxes around it that cut or scroll; null when nothing is. */
  const onView = ({ left, top, right, bottom }, from) => {
    for (let e = from; e && e !== document.body; e = e.parentElement) {
      if (getComputedStyle(e).overflow === 'visible') continue;
      const box = e.getBoundingClientRect();
      [left, top, right, bottom] = [Math.max(left, box.left), Math.max(top, box.top), Math.min(right, box.right), Math.min(bottom, box.bottom)];
    }
    return right > left + 2 && bottom > top + 2 ? { left, top, right, bottom } : null;           // the top edge of the line under a "…" is none
  };
  /** Whether the box that ends with "…" leaves less than half of this line: a clamp often lets the top of the next one stand. */
  const clamped = (el, { top, bottom }) => {
    for (let e = el; e?.closest('[data-cut]'); e = e.parentElement) {
      if (getComputedStyle(e).overflowY === 'visible') continue;
      const box = e.getBoundingClientRect();
      return Math.min(bottom, box.bottom) - Math.max(top, box.top) < (bottom - top) / 2;
    }
    return false;
  };
  const standing = (el) => lines(el).filter((place) => !clamped(el, place));
  const seen = (el) => standing(el).map((place) => onView(place, el)).filter(Boolean);
  /** How far to the right its own text goes, with the words in it that are bold or lie in a box in the line. */
  const endOf = (el) => Math.max(...[el, ...[...el.children].filter((child) => getComputedStyle(child).display.startsWith('inline'))].flatMap(seen).map(({ right }) => right));

  if (keyboard) {
    const field = document.activeElement;
    const { left, top, right, bottom } = field.getBoundingClientRect();
    const long = bottom - top > vh / 2;                // an editor or a long text: he sees the line that he writes, not all of it
    const button = field.form?.querySelector('[type=submit]') ?? [...(field.closest('form')?.querySelectorAll('button') ?? [])].at(-1);
    if (field === document.body) found.add('the field loses the cursor when the keyboard opens');
    else if (long ? top > vh - FINGER || bottom < FINGER : top < -1 || bottom > vh + 1) say(field, 'is hidden by the keyboard');
    else if (!long && right > 0 && has(field) && field.checkVisibility({ opacityProperty: true })) {   // that of a terminal is not to be seen
      const met = document.elementFromPoint((left + right) / 2, (top + bottom) / 2);
      if (met && !field.contains(met) && !met.contains(field)) say(field, `is covered by ${named(met)} while he types`);
    }
    if (button && (button.getBoundingClientRect().top < -1 || button.getBoundingClientRect().bottom > vh + 1)) say(button, 'is hidden by the keyboard');
  }

  /** The words in a field that he does not write himself: a hint, or what is chosen. */
  const given = (el) => (el.matches('select') ? el.selectedOptions[0]?.text : el.matches('input') && !el.value ? el.placeholder : '') ?? '';
  // Measured in the page: a canvas does not know the faces of the page and takes a wider one in their place.
  const meter = document.createElement('i');
  meter.style.cssText = 'position:fixed;top:0;left:0;visibility:hidden;white-space:pre';
  const widthOf = (text, style) => {
    for (const part of ['fontFamily', 'fontSize', 'fontWeight', 'fontStyle', 'fontVariantNumeric', 'letterSpacing', 'textTransform']) meter.style[part] = style[part];
    meter.textContent = text;
    document.body.append(meter);
    const { width } = meter.getBoundingClientRect();
    meter.remove();
    return width;
  };
  /** By how much they are wider than the place inside its padding. They do not scroll, so they have to fit. (`clientWidth` of a field is without its padding.) */
  const givenOver = (el) => {
    const style = getComputedStyle(el);
    const around = ['borderLeftWidth', 'paddingLeft', 'paddingRight', 'borderRightWidth'].reduce((sum, side) => sum + parseFloat(style[side]), 0);
    return Math.round(widthOf(given(el), el.matches('select') ? style : getComputedStyle(el, '::placeholder')) + around - el.offsetWidth);
  };
  /** The box in which its text runs on. */
  const blockOf = (el) => { let e = el; while (getComputedStyle(e).display === 'inline') e = e.parentElement; return e; };
  /** A text that may be shortened says so: one that stops in the middle of a letter looks like a fault, and is one. */
  const broken = (el) => {
    const places = lines(el);
    if (!places.length) return '';
    const block = blockOf(el);
    const style = getComputedStyle(block);
    const own = block.getBoundingClientRect();
    let [right, bottom] = [Math.max(...places.map((place) => place.right)), Math.max(...places.map((place) => place.bottom))];
    // The text of a flex box lies in a box without a name, which gets no "…"; `line-clamp` does nothing in an ordinary block.
    if (style.overflowX !== 'visible' && style.textOverflow === 'ellipsis' && !/flex|grid/.test(style.display)) right = Math.min(right, own.right);
    if (style.webkitLineClamp !== 'none' && style.display !== 'block') bottom = Math.min(bottom, own.bottom);
    for (let e = block; e; e = e.parentElement) {
      const { overflowX, overflowY } = getComputedStyle(e);
      const box = e.getBoundingClientRect();
      if (/hidden|clip/.test(overflowX) && right > box.right + 1) return 'is cut off without "…"';
      if (/hidden|clip/.test(overflowY) && bottom > box.bottom + 3) return 'is cut off below without "…"';
      if (/auto|scroll/.test(overflowX + overflowY)) return '';
    }
    return '';
  };

  for (const el of [...(sheet ? [sheet] : [document.documentElement, document.body]), ...all]) {
    const style = getComputedStyle(el);
    const box = el.getBoundingClientRect();
    if (el.matches('input, select')) {
      const over = given(el) && !(el.closest('[data-cut]') && style.textOverflow === 'ellipsis') && givenOver(el);
      if (over > 2) found.add(`${el.tagName.toLowerCase()} "${given(el).slice(0, 36)}" is too narrow for its words by ${over} px`);
    } else if (!el.matches('textarea, svg')) {
      const [wide, high] = [el.scrollWidth - el.clientWidth, el.scrollHeight - el.clientHeight];
      if (/auto|scroll/.test(style.overflowX) && wide > 1 && !el.closest('[data-sideways]')) say(el, `scrolls sideways by ${wide} px`);
      if (/hidden|clip/.test(style.overflowX) && wide > 1 && !el.closest('[data-cut], [data-sideways]')) say(el, `is cut off by ${wide} px`);
      const past = style.overflowX === 'visible' && !style.display.startsWith('inline') && wide > 1 ? Math.round(endOf(el) - box.right) : 0;
      if (past > 1) say(el, `runs out of its place by ${past} px`);
      // Letters may reach a pixel or two out of a line that stands close.
      if (/hidden|clip/.test(style.overflowY) && high > 3 && !el.closest('[data-cut]')) say(el, `is cut off below by ${high} px`);
      const cut = el.closest('[data-cut]') && !el.closest('[data-sideways]') && speaks(el) && broken(el);
      if (cut) say(el, cut);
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
  for (const el of shown) if (!has(el) && speaks(el) && !el.closest('[aria-hidden="true"]') && !seen(el).length) say(el, 'has no room at all');
  /** What it moves with: a bar that stands fast, a box that scrolls, or the page. */
  const layer = (el) => {
    for (let e = el.parentElement; e && e !== root; e = e.parentElement) {
      const { position, overflowX, overflowY } = getComputedStyle(e);
      if (/fixed|sticky/.test(position) || /auto|scroll/.test(overflowX + overflowY)) return e;
    }
    return root;
  };
  // Two texts side by side that belong to different places need a gap: "Load" and "mercy at 21:58" else read as one word.
  const told = all.filter((el) => speaks(el) && !el.closest('[data-sideways]'));
  told.slice(1).forEach((el, i) => {
    const before = told[i];
    if (blockOf(el) === blockOf(before) || el.contains(before) || before.contains(el) || layer(el) !== layer(before)) return;
    if (el.closest('[data-word]') && el.closest('[data-word]') === before.closest('[data-word]')) return;
    const [a, b] = [seen(before).at(-1), seen(el)[0]];
    const gap = a && b && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 4 ? Math.max(a.left, b.left) - Math.min(a.right, b.right) : 9;
    if (gap < 2) say(el, `${gap < -1 ? 'lies over' : 'touches'} ${named(before)}`);
  });
  if (document.documentElement.scrollWidth > vw + 1) found.add(`the page scrolls sideways by ${document.documentElement.scrollWidth - vw} px`);

  // What he says yes to, or what ends something, stands apart from whatever does the opposite: a thumb misses its mark by some px. Only
  // what moves with it counts, and only what of it is on view: a row that has scrolled under a bar is no neighbour of the bar.
  const ENDS = 'button[data-kind="danger"], button[class^="_hold_"], button:has([data-answer])';
  const controls = all.filter((el) => el.matches(CONTROL));
  for (const el of controls.filter((one) => one.matches(ENDS))) {
    const a = onView(el.getBoundingClientRect(), el.parentElement);
    for (const other of controls) {
      if (!a || other.matches(ENDS) || el.contains(other) || other.contains(el) || layer(other) !== layer(el)) continue;
      const b = onView(other.getBoundingClientRect(), other.parentElement);
      if (!b) continue;
      const gap = Math.max(b.left - a.right, a.left - b.right, b.top - a.bottom, a.top - b.bottom);
      if (gap < 7.5) say(el, `stands ${Math.max(0, Math.round(gap))} px from ${named(other)}`);
    }
  }

  // Each thing brought into view has to be the thing that a finger meets there: so nothing lies over it, no bar covers the last row.
  const ruler = document.documentElement.appendChild(document.createElement('i'));
  ruler.style = `position:fixed;visibility:hidden;padding:${['top', 'right', 'bottom', 'left'].map((side) => `max(env(safe-area-inset-${side}, 0px), var(--tg-safe-area-inset-${side}, 0px))`).join(' ')}`;
  const [above, atRight, below, atLeft] = ['Top', 'Right', 'Bottom', 'Left'].map((side) => parseFloat(getComputedStyle(ruler)[`padding${side}`]));
  ruler.remove();
  /**
   * What is wrong with one place of it. Of a control that is its middle: a second button may lie on its end, as "⋯" on a row. Of its
   * words it is every line from end to end, and here `edges` also counts what the phone keeps for its notch and its line.
   */
  const wrong = (el, place, edges) => {
    const line = place.words ? 1 : 0;
    const view = onView(place.box, line ? el : el.parentElement);
    if (!view && el.closest('[data-cut]')) return '';                    // the part of a text that its "…" stands for
    const { left, top, right, bottom } = view ?? place.box;
    const y = top + Math.min(bottom - top, vh) / 2;
    for (const x of line && edges ? [0.5, 0.1, 0.9] : [0.5]) {
      const met = document.elementFromPoint(left + (right - left) * x, y);
      if (!met) return 'cannot be brought into view';
      if (!el.contains(met) && !met.contains(el)) return `is covered by ${named(met)}`;
    }
    const [middle, half, tall] = [(left + right) / 2, line * (right - left) / 2, line * (bottom - top) / 2 - line * 2];
    const under = y - tall < above || y + tall > vh - below || middle - half < atLeft - 1 || middle + half > vw - atRight + 1;
    return edges && under ? 'lies under the edge that the phone keeps for itself' : '';
  };
  const toMiddle = (el, { top, bottom }) => {
    let box = el.parentElement;
    while (box && !(/auto|scroll/.test(getComputedStyle(box).overflowY) && box.scrollHeight > box.clientHeight)) box = box.parentElement;
    const own = box?.getBoundingClientRect() ?? { top: 0, bottom: vh };
    (box ?? document.scrollingElement).scrollTop += (top + bottom - Math.max(own.top, 0) - Math.min(own.bottom, vh)) / 2;
  };
  for (const el of all) {
    if (!el.isConnected || !(speaks(el) || el.matches(CONTROL)) || getComputedStyle(el).pointerEvents === 'none' || el.closest('[data-sideways]')) continue;
    el.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'instant' });
    const places = () => [...(el.matches(CONTROL) ? [{ box: el.getBoundingClientRect() }] : []), ...standing(el).map((box) => ({ box, words: true }))];
    const [first] = places();
    const there = first && onView(first.box, first.words ? el : el.parentElement);
    let fault = there && there.bottom > 0 && there.top < vh ? wrong(el, first, false) : '';
    // The rest of it he may scroll free himself, as the beginning of a long text: it is looked at again in the middle of the box that scrolls.
    for (let i = 0; !fault && i < places().length; i += 1) {
      if (!wrong(el, places()[i], true)) continue;
      toMiddle(el, places()[i].box);
      fault = places()[i] && wrong(el, places()[i], true);       // a list that is drawn while it scrolls may have taken it away
    }
    if (fault) say(el, fault);
  }
  for (const [el, top, left] of moved) if (el.scrollTop !== top || el.scrollLeft !== left) el.scrollTo({ top, left, behavior: 'instant' });       // for the next size, and its picture
  return [...found];
}

/** Puts the cursor into the first or the last field that is on view; false when there is none, or when the last is the first. */
export function focusField(last = false) {
  const root = [...document.querySelectorAll('dialog[open]')].at(-1) ?? document;
  const fields = [...root.querySelectorAll('textarea, [contenteditable="true"], input:not([type=range]):not([type=checkbox]):not([type=radio]):not([type=hidden])')]
    .filter((el) => !el.matches(':disabled') && !el.readOnly && el.checkVisibility({ visibilityProperty: true }));
  const field = last ? fields.slice(1).at(-1) : fields[0];
  field?.focus();
  return Boolean(field);
}
