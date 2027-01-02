// What can be pressed on a page of the setup, pressed with the mouse and with the keys alone (look.mjs). Not shipped.
const ABLE = 'button, a[href], input';
const HOLD = 1300;                                  // [Remove] acts after a second

/** What stands there and can be pressed: {at, label, kind, held}. */
export const controls = (page) => page.evaluate((able) => [...document.querySelectorAll(able)].map((one, at) => ({
  at, there: Boolean(one.offsetParent) && !one.disabled && !(one.type === 'radio' && one.checked),   // it is chosen already
  label: (one.tagName === 'A' ? new URL(one.href).host : one.getAttribute('aria-label') || one.closest('.choice')?.querySelector('.grow').firstChild.textContent
    || one.labels?.[0]?.textContent || one.firstChild?.textContent || '').trim(),
  kind: one.tagName === 'INPUT' ? one.type : one.tagName.toLowerCase(),
  held: one.classList.contains('danger') && document.querySelector('main').dataset.page === 'remove',
})).filter((one) => one.there), ABLE);

/** Everything that a press may change, in one text; a clock that runs by itself is left out. */
const stands = (page) => page.evaluate(() => {
  const main = document.querySelector('main');
  const inputs = [...main.querySelectorAll('input')].map((one) => [one.value, one.checked, one.className, one.type,
    Boolean(one.offsetParent)].join());
  return [main.dataset.page, main.innerText.replace(/\d+ min \d+ s/g, ''), inputs.join(';'),
    main.querySelector('pre')?.scrollTop ?? ''].join('\n');
});

/** Tab and the arrows only, from where the focus stands on arrival. */
async function reach(page, control) {
  const where = () => page.evaluate(([able, at]) => {
    const wanted = document.querySelectorAll(able)[at], now = document.activeElement;
    return { here: now === wanted, group: now?.type === 'radio' && now.name === wanted?.name,
      ring: getComputedStyle(now).outlineStyle !== 'none' };
  }, [ABLE, control.at]);
  for (let tab = 0; tab < 80; tab += 1) {
    let now = await where();
    for (let arrow = 0; now.group && !now.here && arrow < 6; arrow += 1) {
      await page.keyboard.press('ArrowDown');
      now = await where();
    }
    // The mouse may have left the focus there on the way to this state: then no ring is right.
    if (now.here) return now.ring || !tab ? '' : 'the focus of the keyboard is not seen on it';
    await page.keyboard.press('Tab');
  }
  return 'the keyboard does not reach it';
}

const FAKE = { text: 'x', password: 'x' };

/** Presses it; answers {fault, did}: what was sent and which page came, `nothing` when nobody could see that it was pressed. */
export async function press(page, control, way, sent) {
  for (let known = -1, turn = 0; known !== sent().length && turn < 4; turn += 1) {   // what the page asks by itself, 500 ms later
    known = sent().length;
    await page.waitForTimeout(650);
  }
  const target = page.locator(ABLE).nth(control.at);
  let fault = '', before = await stands(page), first = sent().length;
  if (way === 'keys') {
    fault = await reach(page, control);
    if (fault.includes('reach')) return { fault, did: '' };
    if (control.kind !== 'radio') [before, first] = [await stands(page), sent().length];
  }
  if (control.kind === 'a') {
    const [href, tab] = await target.evaluate((one) => [new URL(one.href).host, one.target]);
    return { fault: tab === '_blank' ? fault : 'the link leaves the setup', did: `opens ${href}` };
  }
  const delay = control.held ? HOLD : 0;
  if (FAKE[control.kind]) {
    if (way === 'mouse') await target.click();
    await page.keyboard.press('End');
    await page.keyboard.type(FAKE[control.kind]);
  } else if (way === 'mouse') {
    await target.click({ delay });
  } else if (control.kind !== 'radio' || !await target.isChecked()) {              // an arrow has chosen the radio already
    await page.keyboard.press(control.kind === 'button' ? 'Enter' : 'Space', { delay });
  }
  let now = before;
  for (let look = 0; look < 16; look += 1) {        // up to 1.6 s until something is seen, then until it is quiet
    await page.waitForTimeout(100);
    const next = await stands(page);
    if (next !== before && next === now && sent().length === first + (look > 5 ? sent().length - first : 0)) break;
    now = next;
  }
  if (!['button', 'a'].includes(control.kind)) await page.waitForTimeout(700);     // an answer is looked at 500 ms later
  const goal = now.split('\n')[0], from = before.split('\n')[0];
  // What a page asks by itself is not what the press did: the start of the bot, a phone, and the bot that is proposed.
  const itself = goal === 'bot' && from !== 'bot' ? /^start|^retest phone|^check bot/ : /^start|^retest phone/;
  const asked = sent().slice(first).filter((one) => !itself.test(one));
  if (now === before && !asked.length) {
    // Pressed again while the sentence about it stands there: it stays, and the focus goes to the field it is about.
    const said = await page.evaluate(() => Boolean(document.querySelector('#result.error')?.textContent));
    return { fault, did: said ? 'the sentence stays' : 'nothing' };
  }
  return { fault, did: [asked.join(' + '), goal === from ? '' : `> ${goal}`].filter(Boolean).join(' ') || 'here' };
}
