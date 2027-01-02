// Faults planted into a copy of a picture, so that a looker who does not look is found out (visual-check.md 4). Each is made in
// the page itself before it is photographed once more, and each is large enough to be seen by eye.

/** Runs in the page: whether somebody sees the element. A row under a phone's tab bar is on the screen and nobody sees it. */
const onView = (el) => {
  const box = el.getBoundingClientRect();
  return box.top > 0 && box.bottom < innerHeight && [0.2, 0.5, 0.8].every((at) => el.contains(document.elementFromPoint(box.left + box.width * at, box.top + box.height / 2)));
};

/** Runs in the page: the first element of a kind that is on view and large enough. */
const FAULTS = {
  cut: () => {
    const text = [...document.querySelectorAll('h1, h2, h3, p, b, span, button')].find((el) => el.childElementCount === 0 && el.innerText.trim().length > 8 && window.qaOnView(el) && el.getBoundingClientRect().width > 90);
    if (!text) return false;
    // Of the text's own width: 45 % of the parent cuts nothing off a short label in a wide button.
    Object.assign(text.style, { display: 'block', maxWidth: `${text.getBoundingClientRect().width * 0.45}px`, overflow: 'hidden', whiteSpace: 'nowrap', textOverflow: 'clip' });
    return true;
  },
  over: () => {
    const [first, second] = [...document.querySelectorAll('button')].filter((el) => window.qaOnView(el) && el.getBoundingClientRect().width > 60);
    if (!second) return false;
    const [a, b] = [first.getBoundingClientRect(), second.getBoundingClientRect()];
    Object.assign(second.style, { position: 'relative', zIndex: 5, transform: `translate(${(a.left - b.left) * 0.7}px, ${(a.top - b.top) * 0.7}px)`, background: 'Canvas' });
    return true;
  },
  faint: () => {
    const texts = [...document.querySelectorAll('h1, h2, h3, p, b, span')].filter((el) => el.childElementCount === 0 && el.innerText.trim().length > 4 && window.qaOnView(el)).slice(0, 6);
    if (!texts.length) return false;
    for (const el of texts) Object.assign(el.style, { color: 'color-mix(in srgb, currentColor 14%, Canvas)', webkitTextFillColor: 'color-mix(in srgb, CanvasText 14%, Canvas)' });
    return true;
  },
  shift: () => {
    const rows = [...document.querySelectorAll('li, [class*="row"], [class*="tile"], button')].filter((el) => window.qaOnView(el) && el.getBoundingClientRect().width > 120);
    if (rows.length < 2) return false;
    rows[1].style.transform = 'translateX(28px)';
    return true;
  },
  /** `[wrong, right]`: the name of another PC where this one is meant. */
  name: ([wrong, right]) => {
    let done = false;
    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walk.nextNode(); node; node = walk.nextNode()) {
      if (node.textContent.includes(right) && window.qaOnView(node.parentElement)) { node.textContent = node.textContent.replaceAll(right, wrong); done = true; }
    }
    return done;
  },
};

export const KINDS = Object.keys(FAULTS);

/** Plants the fault of `kind`, or the next one that changes the picture. Returns what it planted, or null. */
export async function plant(page, turn, names = []) {
  await page.evaluate(`window.qaOnView = ${onView}`);
  const before = await page.screenshot();
  for (let i = 0; i < KINDS.length; i += 1) {
    const kind = KINDS[(turn + i) % KINDS.length];
    if (kind === 'name' && names.length < 2) continue;
    // A fault that nobody can see would fail an honest looker.
    if (await page.evaluate(FAULTS[kind], kind === 'name' ? [names[1], names[0]] : undefined) && !before.equals(await page.screenshot())) return kind;
  }
  return null;
}
