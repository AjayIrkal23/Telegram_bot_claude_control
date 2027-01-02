// The kinds of control of visual-check.md 2: which of them stands on the page, and what a finger, a mouse and a keyboard do with each.

/** Runs in the page: every control that he can reach now. `window.__targets` keeps the elements in the same order. */
function discover() {
  const HANDLER = /^on(Click|DoubleClick|PointerDown|PointerUp|MouseDown|KeyDown|KeyUp|Change|Input|Submit|ContextMenu|Scroll|TouchStart|TouchEnd|Drop|DragStart|Toggle)$/;
  const NATIVE = 'a[href], summary, button, input:not([type=hidden]), select, textarea, [role=button], [role=tab], [role=switch], [role=option], [role=menuitem], [role=radio], [role=checkbox], [role=slider]';
  const qa = window.__qa;
  const propsOf = (el) => el[Object.keys(el).find((key) => key.startsWith('__reactProps$'))];
  const madeOf = (el) => qa?.made.get(propsOf(el) ?? el);
  // A component that hands a handler on inside one of its own leaves only its own line on the element: the caller's handler is on
  // the component above. Without it all buttons of the kit are one row, of which three are pressed. The walk goes on through the
  // elements that the same file drew (a row draws a box round its button) and ends at the first one of another file.
  const file = (key) => key?.split(/[#:]/)[0];
  const handed = (el) => {
    const keys = [];
    const own = file(madeOf(el));
    for (let up = el[Object.keys(el).find((key) => key.startsWith('__reactFiber$'))]?.return; up && (typeof up.type !== 'string' || (own && file(qa?.made.get(up.memoizedProps)) === own)); up = up.return) {
      for (const [name, value] of Object.entries(up.memoizedProps ?? {})) if (/^on[A-Z]/.test(name)) keys.push(...(value?.__qa ?? []));
    }
    return keys;
  };
  const modal = [...document.querySelectorAll('dialog:modal')].at(-1);
  const found = [];
  for (const el of (modal ?? document.body).querySelectorAll('*')) {
    const props = propsOf(el) ?? {};
    // A box that only hears what the fields in it say (their change comes up to it) is no control itself.
    const handlers = Object.entries(props).filter(([name, value]) => HANDLER.test(name) && value?.__qa && (el.matches(NATIVE) || !/^on(Change|Input)$/.test(name)));
    const keys = [...new Set([...handlers.flatMap(([, value]) => value.__qa), ...(handlers.length ? handed(el) : [])])];
    if (!el.matches(NATIVE) && typeof el.onclick !== 'function' && !keys.length) continue;
    // A box that only takes what is dropped on it, or a form, which its button and its fields send, has nothing that a press could do:
    // a step has to drop, or the line is missed.
    if (!el.matches(NATIVE) && typeof el.onclick !== 'function' && handlers.length && handlers.every(([name]) => /^on(Drop|Submit)$/.test(name))) continue;
    if (el.closest('[inert], .vh') || !el.checkVisibility({ visibilityProperty: true, opacityProperty: true })) continue;
    const box = el.getBoundingClientRect();
    // A line drawn one pixel thin may have a wider area to hit (the edge between two lists): what a pointer finds beside it counts.
    const [thin, flat] = [box.width < 2, box.height < 2];
    const beside = () => [-3, 3].some((by) => el.contains(document.elementFromPoint(box.left + box.width / 2 + (thin ? by : 0), box.top + box.height / 2 + (flat ? by : 0))));
    if ((thin || flat) && ((thin && flat) || !beside())) continue;
    const tag = el.tagName.toLowerCase();
    const role = el.getAttribute('role') ?? '';
    // A field goes by its label before what stands in it: the name is printed above the pictures.
    const label = (el.getAttribute('aria-label') || el.labels?.[0]?.innerText || el.innerText || el.placeholder || el.getAttribute('title') || el.value || '').replace(/\s+/g, ' ').trim().slice(0, 60);
    const names = handlers.map(([name]) => name);
    // A row that watches the finger for its long press has a click and a menu: it is pressed as a button, not dragged.
    const held = names.includes('onClick') && names.includes('onContextMenu');
    const type = el.getAttribute('type') ?? '';
    const kind = tag === 'select' ? 'choose' : type === 'range' ? 'slider' : tag === 'textarea' || (tag === 'input' && !/checkbox|radio|button|submit|file/.test(type)) ? 'field'
      : /checkbox|radio/.test(type) || /switch|checkbox|radio/.test(role) ? 'switch' : names.includes('onPointerDown') && /^Hold/.test(label) ? 'hold'
        : role === 'slider' || role === 'separator' || (names.includes('onPointerDown') && props.onPointerMove && !held) ? 'drag' : tag === 'a' ? 'link' : tag === 'summary' ? 'summary'
          : names.every((name) => name === 'onScroll') && names.length && !el.matches(NATIVE) ? 'scroll'
            : names.some((name) => /^onKey/.test(name)) && names.every((name) => /^on(Key|Scroll)/.test(name)) && !el.matches(NATIVE) ? 'keys' : 'button';
    // The files that wrote the element, what is around it and what is in it: whose control it is.
    const around = [];
    for (let e = el; e; e = e.parentElement) around.push(madeOf(e));
    // A box that only takes keys or scrolls holds half the page: what stands in it does not make it the area's.
    if (el.matches(NATIVE)) for (const e of el.querySelectorAll('*')) around.push(madeOf(e));
    found.push({
      el, kind, label, made: madeOf(el) ?? null, keys, around: around.filter(Boolean), menu: names.includes('onContextMenu'),
      off: el.matches(':disabled, [aria-disabled="true"]'), fixed: el.readOnly === true, pressed: el.getAttribute('aria-pressed') ?? el.getAttribute('aria-checked') ?? el.getAttribute('aria-selected'),
      // The one of a row that is chosen already, the link to the page that is open, and a box that stands at its end already (or
      // holds all it has): pressing it has nothing to do.
      rests: (/^(radio|tab|option|treeitem)$/.test(role) && [el.getAttribute('aria-checked'), el.getAttribute('aria-selected')].includes('true'))
        || ['page', 'location', 'true'].includes(el.getAttribute('aria-current'))
        || (names.length > 0 && names.every((name) => name === 'onScroll') && el.scrollTop >= el.scrollHeight - el.clientHeight - 1 && el.scrollLeft >= el.scrollWidth - el.clientWidth - 1)
        // A row of tabs or a list with one choice has nowhere to go to.
        || (/^(tablist|listbox|tree)$/.test(role) && el.querySelectorAll('[role=tab], [role=option], [role=treeitem]').length < 2)
        // A box round controls of its own that only hears the mouse go down, to keep the cursor where he types: nothing is to be seen.
        || (!el.matches(NATIVE) && !el.hasAttribute('tabindex') && names.length > 0 && names.every((name) => name === 'onMouseDown') && Boolean(el.querySelector(NATIVE))),
      // A form, and a box round controls of its own that only keeps the cursor where it is (a press does not take it), cannot take
      // the focus: their keys are those of what stands in them. A box that acts by itself and takes no focus stays a fault.
      noKeys: tag === 'form' || (!el.matches(NATIVE) && !el.hasAttribute('tabindex') && names.length > 0
        && ((names.every((name) => /^on(Mouse|Pointer)Down$/.test(name)) && Boolean(el.querySelector(NATIVE)))
          // The right button on what a row of a list shows: the keys reach the row, and that is pressed itself.
          || (names.every((name) => name === 'onContextMenu') && Boolean(el.closest('[role=option], [role=treeitem]'))))),
    });
  }
  window.__targets = found.map((one) => one.el);
  return found.map(({ el, ...one }, index) => ({ ...one, index }));
}

export const targets = (page) => page.evaluate(discover);
export const handleOf = (page, index) => page.evaluateHandle((i) => window.__targets[i], index);

/** What makes two targets the same press: the same code, the same word and the same state. */
export const signature = (target) => [target.kind, target.made, target.keys.join(' '), target.label.replace(/\d+/g, '0'), target.off, target.pressed].join('|');

/** What is done with a kind; a phone is tapped, a computer is clicked and worked with the keyboard. */
export function hows(target, phone) {
  const press = phone ? ['tap'] : target.noKeys ? ['click'] : ['click', 'enter', 'space'];
  const by = {
    button: press, summary: press, link: phone ? ['tap'] : ['click', 'enter'], switch: phone ? ['tap', 'back'] : ['click', 'space'],
    // A field that only shows a text takes none.
    hold: ['hold', 'early'], field: target.fixed ? ['long', 'paste'] : ['type', 'long', 'empty', 'paste'], choose: ['each'], slider: ['arrows', 'ends'], drag: ['drag', 'arrows'],
    scroll: ['scroll'], keys: ['arrows'],
  }[target.kind];
  return target.menu ? [...by, phone ? 'long' : 'right'] : by;
}

/** The target of a chain again, on a page that was opened anew. */
export const find = async (page, wanted) => (await targets(page)).filter((t) => signature(t) === wanted.sig)[wanted.nth];

/** What stands on the page now that `belongs`, in a sheet all; of many rows with one function the first, another one and the last. */
export async function pressable(page, belongs, depth) {
  const all = (await targets(page)).filter((t) => !t.off);
  const picked = all.filter((t) => belongs(t) || depth);
  const rows = Object.groupBy(picked, (t) => `${t.made}|${t.keys}`);
  const kept = new Set(Object.values(rows).flatMap((group) => [group[0], group.find((t) => t.label !== group[0].label), group.at(-1)]).filter(Boolean));
  const seen = new Map();
  return all.map((t) => {
    const sig = signature(t);
    const nth = seen.get(sig) ?? 0;
    seen.set(sig, nth + 1);
    return { ...t, sig, nth };
  }).filter((t, i) => kept.has(all[i]));
}

/** Hows that must not send anything: the finger lets go too early. */
export const HOLDS_BACK = new Set(['early']);
const LONG = 'A long text of one hundred and eighty characters, as a path or a command can be, that has to stay inside its field without pushing anything out of the page or over a button';

async function middle(el) {
  await el.scrollIntoViewIfNeeded({ timeout: 1500 });
  const box = await el.boundingBox();
  return [box.x + box.width / 2, box.y + box.height / 2];
}

/** A row of a list that keeps the keyboard itself, as a file tree does: no Tab reaches it, the arrows of the list do. */
const isRow = (el) => el.evaluate((node) => Boolean(node.id && node.matches('[role=option], [role=treeitem]') && node.closest('[aria-activedescendant]')));

/**
 * Puts the keyboard where a key reaches `el`, as he does it. What cannot take the focus gets none: the keys would work
 * whatever has it. True for a row of a list: the arrows that led there have changed the page already.
 */
async function reach(page, el) {
  if (!await isRow(el)) {
    await el.focus();
    await el.evaluate((node) => { if (!node.contains(document.activeElement)) document.activeElement?.blur(); });
    return false;
  }
  await el.evaluate((node) => node.closest('[aria-activedescendant]').focus());
  let was;
  for (let step = 0; step < 100; step += 1) {
    const [now, key] = await el.evaluate((node) => {
      const id = node.closest('[aria-activedescendant]').getAttribute('aria-activedescendant');
      const on = document.getElementById(id);
      return [id, on === node ? null : !on ? 'Home' : on.compareDocumentPosition(node) & Node.DOCUMENT_POSITION_FOLLOWING ? 'ArrowDown' : 'ArrowUp'];
    });
    if (!key) return true;
    if (now === was) break;
    was = now;
    await page.keyboard.press(key);
  }
  await page.evaluate(() => document.activeElement?.blur());           // the arrows do not lead there
  return true;
}

/** Whether he sees where the keyboard stands: two pictures of the control, without the focus and with it. */
export async function focusSeen(page, el) {
  const row = await isRow(el);
  if (row) await reach(page, el);                    // the list brings the row into view: before its place is read
  const box = await el.boundingBox();
  if (!box) return true;
  // The mark of a row lies inside it; the ring round the whole list beside it does not count.
  const edge = row ? -3 : 4;
  const clip = { x: Math.max(0, box.x - edge), y: Math.max(0, box.y - edge), width: box.width + 2 * edge, height: box.height + 2 * edge };
  // One that has the focus already (the first of Telegram's popup) would give two pictures that are alike.
  await el.evaluate((node) => { const held = document.activeElement; if (held === node || (node.id && held?.getAttribute('aria-activedescendant') === node.id)) held.blur(); });
  await page.keyboard.press('Shift');
  const plain = await page.screenshot({ clip });
  await (row ? reach(page, el) : el.focus());
  return !plain.equals(await page.screenshot({ clip }));
}

/** Runs in the page: whether the keyboard is back where it belongs, now that the sheet that `el` opened is closed. */
export function focusBack(el) {
  const held = document.activeElement;
  // A control that is gone from view, as in a sheet that another one replaced, cannot have it back.
  if (!el.isConnected || !el.checkVisibility() || el.contains(held) || (window.__qaKept && held === window.__qaWas)) return true;
  // A terminal takes the keyboard back on purpose, so that he types on. What cannot have it (a row of a tree) is held by the box around it.
  const can = 'a[href], button, input, select, textarea, summary, [tabindex]';
  return Boolean(held?.closest('.xterm')) || (!el.matches(can) && el.closest(can) === held);
}

/** `pressed` takes a picture while the button is down. */
export async function perform(page, el, how, pressed) {
  const options = { timeout: 1500 };
  if (how === 'tap') return el.tap(options);
  // A switch whose first tap takes it away (its sheet closes) or puts a question over it leaves nothing to switch back.
  if (how === 'back') {
    await el.tap(options);
    await page.waitForTimeout(300);
    await pressed();                                       // what the first tap changed: the second takes it back
    const free = () => el.evaluate((node) => node.isConnected && ([...document.querySelectorAll('dialog:modal')].at(-1)?.contains(node) ?? true));
    // A question that the PC asks can come later than that: then it lies over the switch, and there is nothing to switch back either.
    return await free() ? el.tap(options).catch(async (error) => { if (await free()) throw error; }) : undefined;
  }
  if (how === 'click') {
    await el.hover(options);
    await page.mouse.down();
    await pressed();
    return page.mouse.up();
  }
  if (how === 'right') return el.click({ ...options, button: 'right' });
  if (how === 'hold' || how === 'early' || how === 'long') {
    const [x, y] = await middle(el);
    await page.mouse.move(x, y);
    await page.mouse.down();
    await page.waitForTimeout(how === 'early' ? 300 : 700);
    await pressed();
    if (how !== 'early') await page.waitForTimeout(700);
    return page.mouse.up();
  }
  if (how === 'enter' || how === 'space') {
    await pressed(await reach(page, el));
    return page.keyboard.press(how === 'enter' ? 'Enter' : ' ');
  }
  if (how === 'type') return el.fill('notes', options);
  if (how === 'long') return el.fill(LONG, options);
  if (how === 'empty') { await el.fill('a', options); return el.fill('', options); }
  if (how === 'paste') { await el.focus(); return page.keyboard.insertText('pasted words'); }
  if (how === 'each') {
    const values = await el.evaluate((select) => [...select.options].map((option) => option.value).slice(0, 4));
    for (const value of [...values, values[0]]) await el.selectOption(value, options);
    return null;
  }
  if (how === 'arrows') {
    await el.focus();
    for (const key of ['ArrowRight', 'ArrowDown']) await page.keyboard.press(key);
    await pressed();                    // all four end where they began (a divider goes there and back): looked at half way too
    for (const key of ['ArrowUp', 'ArrowLeft']) await page.keyboard.press(key);
    return null;
  }
  if (how === 'ends') { await el.focus(); await page.keyboard.press('End'); await page.keyboard.press('Home'); return null; }
  if (how === 'drag') {
    const [x, y] = await middle(el);
    await page.mouse.move(x, y);
    await page.mouse.down();
    await page.mouse.move(x + 80, y + 40, { steps: 4 });
    await pressed();
    await page.mouse.move(x - 40, y - 20, { steps: 4 });
    return page.mouse.up();
  }
  if (how === 'scroll') return el.evaluate((box) => { box.scrollTop = box.scrollHeight; box.scrollLeft = box.scrollWidth; });
  throw new Error(`no such press: ${how}`);
}
