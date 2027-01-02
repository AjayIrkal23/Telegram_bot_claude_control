// Contrast as it is painted (look.mjs): the page is photographed without its letters, and each text is held against the pixels of
// its own place. So the ground picture, the glass and its blur are measured too, which no reading of the style sheets can do.

const HIDE = `*, *::before, *::after, *::placeholder { -webkit-text-fill-color: transparent !important; text-shadow: none !important;
  text-decoration-color: transparent !important; caret-color: transparent !important; transition: none !important }
  svg text, svg tspan { fill: transparent !important }
  .cm-cursorLayer { display: none !important }`;                          /* the editor's cursor is a bar, not the ground of a word */
const TALLEST = 4000;
const TURNS = 12;

/** Runs in the page: every text that he can read now, with its colour and where its letters stand. */
function texts() {
  const paint = new OffscreenCanvas(1, 1).getContext('2d', { willReadFrequently: true });
  const rgba = (css) => {                       // a canvas turns every form of a colour into the four bytes that are painted
    paint.clearRect(0, 0, 1, 1);
    paint.fillStyle = css;
    paint.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = paint.getImageData(0, 0, 1, 1).data;
    return [r, g, b, a / 255];
  };
  /** Where the letters of a field stand: inside its border and padding, not wider and on no more lines than they take. */
  const written = (el, style, hint) => {
    const box = el.getBoundingClientRect();
    const px = (name) => parseFloat(style[name]) || 0;
    const left = box.left + px('borderLeftWidth') + px('paddingLeft');
    const top = box.top + px('borderTopWidth') + px('paddingTop');
    const width = box.right - px('borderRightWidth') - px('paddingRight') - left;
    const height = box.bottom - px('borderBottomWidth') - px('paddingBottom') - top;
    const said = el.tagName === 'SELECT' ? el.selectedOptions[0]?.text ?? '' : hint ? el.placeholder
      : el.type === 'password' ? '•'.repeat(el.value.length) : el.value;
    paint.font = `${style.fontStyle} ${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
    const long = paint.measureText(said).width;
    const area = el.tagName === 'TEXTAREA';
    const line = px('lineHeight') || px('fontSize') * 1.2;
    const wide = Math.min(width, long);
    const tall = Math.min(height, area ? Math.ceil(long / width) * line : line);
    const x = left + (style.textAlign === 'center' ? (width - wide) / 2 : /right|end/.test(style.textAlign) ? width - wide : 0);
    const y = area ? top : top + (height - tall) / 2;
    return { left: x, top: y, right: x + wide, bottom: y + tall };
  };
  /** Read only where nothing lies over it: a row that has half gone under a bar is judged when it has been scrolled clear. */
  const clear = (el, { left, top, right, bottom }) => [[0.5, 0.5], [0.05, 0.2], [0.95, 0.2], [0.05, 0.8], [0.95, 0.8]].every(([x, y]) => {
    const met = document.elementFromPoint(left + (right - left) * x, top + (bottom - top) * y);
    return met !== null && (el.contains(met) || met.contains(el));
  });
  const found = [];
  const range = document.createRange();
  for (const el of document.querySelectorAll('body *')) {
    const field = el.matches('textarea, select, input:not([type=range], [type=checkbox], [type=radio], [type=hidden], [type=color], [type=file])');
    const words = [...el.childNodes].filter((node) => node.nodeType === 3 && node.textContent.trim());
    const hint = field && !el.value && el.tagName !== 'SELECT';
    if (field ? hint && !el.placeholder : !words.length) continue;
    // `.vh` is for a screen reader alone; what is switched off need not be readable (WCAG 1.4.3).
    if (el.closest('.vh, [disabled], [aria-disabled="true"]') || !el.checkVisibility({ visibilityProperty: true, opacityProperty: true })) continue;
    const style = getComputedStyle(el);
    const color = rgba(el instanceof SVGElement ? style.fill : hint ? getComputedStyle(el, '::placeholder').color : style.webkitTextFillColor);
    for (let e = el; e; e = e.parentElement) color[3] *= Number(getComputedStyle(e).opacity);
    if (color[3] < 0.05) continue;
    const clips = [{ left: 0, top: 0, right: innerWidth, bottom: innerHeight }];
    for (let e = el; e && e !== document.body; e = e.parentElement) if (getComputedStyle(e).overflow !== 'visible') clips.push(e.getBoundingClientRect());
    const lines = field ? [written(el, style, hint)] : words.flatMap((node) => { range.selectNodeContents(node); return [...range.getClientRects()]; });
    const kept = [el.style.getPropertyValue('pointer-events'), el.style.getPropertyPriority('pointer-events')];
    el.style.setProperty('pointer-events', 'auto', 'important');          // a text that lets a finger through is still read
    const rects = lines.map((line) => clips.reduce((box, clip) => ({
      left: Math.max(box.left, clip.left), top: Math.max(box.top, clip.top), right: Math.min(box.right, clip.right), bottom: Math.min(box.bottom, clip.bottom),
    }), line)).filter((rect) => rect.right - rect.left >= 2 && rect.bottom - rect.top >= 2 && clear(el, rect));
    el.style.setProperty('pointer-events', ...kept);
    if (!rects.length) continue;
    const size = parseFloat(style.fontSize);
    const need = size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700) ? 3 : 4.5;
    const says = (el.innerText || el.value || el.placeholder || el.textContent).replace(/\s+/g, ' ').trim().slice(0, 40);
    found.push({ name: `${el.tagName.toLowerCase()} "${says}"`, color, need, rects });
  }
  return found;
}

/** Runs in the page: the photograph without letters, read at the places of the letters. Of each text the worst 2 % are left out. */
async function judge({ png, list }) {
  const image = await createImageBitmap(new Blob([Uint8Array.from(atob(png), (c) => c.charCodeAt(0))], { type: 'image/png' }));
  const paint = new OffscreenCanvas(image.width, image.height).getContext('2d', { willReadFrequently: true });
  paint.drawImage(image, 0, 0);
  const light = ([r, g, b]) => {
    const [x, y, z] = [r, g, b].map((v) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
    return 0.2126 * x + 0.7152 * y + 0.0722 * z;
  };
  return list.flatMap(({ name, color: [r, g, b, a], need, rects }) => {
    const ratios = [];
    for (const { left, top, right, bottom } of rects) {
      // The place of a line is higher than its letters, and in a tight box it reaches into what stands above and below.
      const spare = (bottom - top) * 0.15;
      const [x, y] = [Math.ceil(left), Math.ceil(top + spare)];
      const { data } = paint.getImageData(x, y, Math.max(1, Math.floor(right) - x), Math.max(1, Math.floor(bottom - spare) - y));
      for (let i = 0; i < data.length; i += 4) {
        const under = [data[i], data[i + 1], data[i + 2]];
        const [hi, lo] = [light(under.map((v, n) => [r, g, b][n] * a + v * (1 - a))), light(under)].sort((p, q) => q - p);
        ratios.push((hi + 0.05) / (lo + 0.05));
      }
    }
    const got = ratios.sort((p, q) => p - q)[Math.floor(ratios.length * 0.02)];
    return got < need ? [`${name}: ${got.toFixed(2)}:1, needs ${need}`] : [];
  });
}

/**
 * Runs in the page: until it stands. Two frames, then what comes in or changes its colour; a countdown goes on longer than
 * anybody waits.
 */
export async function still() {
  for (let frame = 0; frame < 2; frame += 1) await new Promise(requestAnimationFrame);
  await new Promise((done) => { requestIdleCallback(done, { timeout: 1000 }); });
  await Promise.race([
    Promise.allSettled(document.getAnimations().filter(({ effect }) => effect.getComputedTiming().endTime !== Infinity).map(({ finished }) => finished)),
    new Promise((done) => { setTimeout(done, 1000); }),
  ]);
}

const textOf = (fault) => fault.slice(0, fault.lastIndexOf('": '));

/** A list that lives (processes) may move between the reading and the photograph. What is wrong is still wrong at a second look. */
async function onView(page) {
  const first = await look(page);
  if (!first.length) return first;
  const again = new Set((await look(page)).map(textOf));
  return first.filter((fault) => again.has(textOf(fault)));
}

async function look(page) {
  await page.evaluate(still);                      // a colour that is on its way would be judged as it is half way
  // A short message lets a finger through, so `clear` would look through it and judge what lies under it on the ground of the message.
  const solid = await page.addStyleTag({ content: '[popover]:popover-open > * { pointer-events: auto !important }' });
  const list = await page.evaluate(texts);
  await solid.evaluate((tag) => tag.remove());
  const style = await page.addStyleTag({ content: HIDE });
  const png = await page.screenshot({ animations: 'disabled', caret: 'hide', scale: 'css' });
  await style.evaluate((tag) => tag.remove());
  return page.evaluate(judge, { png: png.toString('base64'), list });
}

/** Runs in the page: how far its longest box goes on below what is on view. */
const below = () => Math.max(0, ...[...document.querySelectorAll('*')]
  .filter((el) => el === document.documentElement || /auto|scroll/.test(getComputedStyle(el).overflowY)).map((el) => el.scrollHeight - el.clientHeight));

/**
 * Runs in the page: every box that scrolls goes to its top, or on by most of what it shows; false when all stand at their end. A page
 * waits until the boxes in it are through: else a list has gone out of view before its end is.
 */
function goOn(toTop) {
  const boxes = [...document.querySelectorAll('*')].filter((el) => el === document.documentElement || /auto|scroll/.test(getComputedStyle(el).overflowY));
  const to = (el, top) => { const before = el.scrollTop; el.scrollTo({ top, behavior: 'instant' }); return el.scrollTop > before + 1; };
  if (toTop) return boxes.forEach((el) => to(el, 0));
  let left = boxes.filter((el) => el === document.documentElement || (el.getBoundingClientRect().bottom > 0 && el.getBoundingClientRect().top < innerHeight));
  while (left.length) {
    const inner = left.filter((el) => !left.some((other) => other !== el && el.contains(other)));
    if (inner.filter((el) => to(el, el.scrollTop + el.clientHeight * 0.8)).length) return true;
    left = left.filter((el) => !inner.includes(el));
  }
  return false;
}

/**
 * Every text with too little contrast, also below the fold: what scrolls is looked at once more in a window that is tall enough, and
 * what is longer still, or lies in a box of a fixed height, is scrolled through. Of a list of thousands that is the beginning.
 */
export async function contrast(page) {
  const found = new Map();           // one line for each text: the glass above it may look a little different in the next picture
  const read = async () => {
    for (const fault of await onView(page)) {
      const text = textOf(fault);
      if (!found.has(text)) found.set(text, fault);
    }
  };
  await read();
  const size = page.viewportSize();
  const more = await page.evaluate(below);
  if (more > 1) {
    const places = await page.evaluateHandle(() => [...document.querySelectorAll('*')].filter((el) => el.scrollTop).map((el) => [el, el.scrollTop]));
    await page.setViewportSize({ width: size.width, height: Math.min(size.height + more, TALLEST) });
    await page.waitForTimeout(150);
    await page.evaluate(goOn, true);
    await read();
    for (let turn = 0; turn < TURNS && await page.evaluate(goOn, false); turn += 1) {
      await page.waitForTimeout(80);
      await read();
    }
    await page.setViewportSize(size);
    await page.waitForTimeout(150);
    await page.evaluate(goOn, true);
    await places.evaluate((list) => list.forEach(([el, top]) => el.scrollTo({ top, behavior: 'instant' })));
    // A list that draws only what is in view is empty for a moment after a scroll: what looks next would find no rows.
    await page.waitForTimeout(150);
    await page.evaluate(still);
  }
  return [...found.values()];
}
