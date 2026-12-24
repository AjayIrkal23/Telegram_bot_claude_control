// What the parts of check.mjs share: a window with the editor in it, a finger, and the keyboard of a phone.
import { stage } from '../../../../scripts/stage.mjs';
import { pcOf } from '../scenes.mjs';
import { AT, FakeDisk, files, PROJECT } from '../testing/project.ts';

export const PHONE = { width: 390, height: 844, touch: true, scale: 2 };
export const DESK = { width: 1440, height: 900, scale: 1 };
export const result = { failed: 0 };
export const say = (good, what, more = '') => { if (!good) result.failed += 1; console.log(`${good ? 'ok  ' : 'FAIL'} ${what}${more && ` (${more})`}`); };
export const at = (name) => `${PROJECT.root}/${name}`;
export const button = (page, name) => page.getByRole('button', { name, exact: true });

/** Opens one file. `disk` is the PC's, for whoever wants to be Claude. */
export async function open(dist, { size = PHONE, text, path = AT, ...more } = {}) {
  const disk = new FakeDisk({ ...files(), ...(text === undefined ? {} : { [path]: text }) });
  const now = await stage({ dist, size, door: 'web', path: ['mercy', 'files', 'code', path], pcs: { mercy: pcOf({ disk, ...more }) } });
  await now.page.locator('.cm-content').first().waitFor();
  await now.page.waitForTimeout(500);
  const cdp = await now.page.context().newCDPSession(now.page);
  const save = async () => { await button(now.page, 'Save').click(); await now.page.waitForTimeout(400); return disk.text(path); };
  return { ...now, disk, cdp, save };
}

/** The end of the line, with a finger. */
export async function tapEnd(page, line) {
  const box = await page.locator('.cm-line').nth(line).boundingBox();
  await page.touchscreen.tap(box.x + box.width - 4, box.y + box.height / 2);
  await page.waitForTimeout(150);
}

/** A word as the keyboard of Android writes it: under construction letter by letter, then done. */
export async function compose(cdp, word, after = '') {
  for (let i = 1; i <= word.length; i += 1) await cdp.send('Input.imeSetComposition', { text: word.slice(0, i), selectionStart: i, selectionEnd: i });
  await cdp.send('Input.insertText', { text: word });
  if (after) await cdp.send('Input.insertText', { text: after });
}
