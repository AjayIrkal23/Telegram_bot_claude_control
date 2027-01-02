// What the lists of states of the setup are made of (vpc/web/qa/states/setup.mjs, owner-states.mjs, after.mjs,
// removal.mjs, trouble.mjs). Not shipped.
import { to } from '../../web/qa/steps/setup.mjs';

export const same = /with my login/;
/** girni on 26 December: the bot that runs there, others with the same login, an address, the web login on. */
export const HIS = { name: 'girni', shared: same, login: /Set it now/ };
export const his = { scene: 'bot', at: 23, line: '14 of 29: ffmpeg' };
/** It names the step that failed. `back` is the run's put_back: all came back, not all, or (null) there was nothing to
 *  put back. Each has its own sentence or none (run.js `then`). */
export const failed = async (m, step, back = true) => {
  await m.tell('do failed');
  await m.sees(`It did not work: ${step}`);
  const text = await m.page.locator('main').innerText();
  if (text.includes('Everything is as before.') !== (back === true)) throw new Error(`as before: not ${back === true}`);
  if (text.includes('Not everything could be put back') !== (back === false)) throw new Error(`not put back: not ${back === false}`);
};
export const s = (id, scene, go, more = {}) => ({ id, scene: typeof scene === 'string' ? { scene } : scene, go, ...more });
export const at = (page, said, then) => async (m) => {
  await to(m, page, said);
  await then?.(m);
};
/** His run, waited for until a step is running. */
export const ran = (id, more, then, extra) => s(id, { again: 'new', ...his, ...more }, async (m) => {
  await m.on('run');
  await m.page.locator('.running').waitFor();
  await then?.(m);
}, extra);
