// The scenes of compare.mjs with less motion, less transparency, and a font of 130 %.
import { scenes as all } from './compare.mjs';
const pick = (name) => all.find((one) => one.name === name);
const media = (feature) => async (page) => {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: feature, value: 'reduce' }] });
};
const large = async (page) => { await page.evaluate(() => { document.documentElement.style.fontSize = '130%'; }); await page.waitForTimeout(200); };
const how = { solid: media('prefers-reduced-transparency'), still: media('prefers-reduced-motion'), large };
export const scenes = Object.entries(how).flatMap(([kind, run]) => ['home', 'restart', 'unlock', 'keep', 'settings', 'overview'].map((name) => ({
  ...pick(name), name: `${kind}-${name}`, do: async (now) => { await run(now.page); await pick(name).do?.(now); },
})));
// A white window on both PCs, below a question and below the change that waits.
const white = async ({ page }) => page.evaluate(async () => {
  for (const name of ['mercy', 'girni']) {
    const canvas = Object.assign(document.createElement('canvas'), { width: 640, height: 360 });
    const pen = canvas.getContext('2d'); pen.fillStyle = '#fff'; pen.fillRect(0, 0, 640, 360);
    await window.keepPicture(name, canvas);
  }
});
for (const name of ['restart', 'keep-home']) for (const [i, size] of [{ width: 390, height: 844, touch: true }, { width: 844, height: 390, touch: true }, { width: 1440, height: 900 }].entries()) scenes.push({
  ...pick('restart'), name: `white${i}-${name}`, set: { ...pick('restart').set, size }, do: async (now) => {
    await now.page.waitForTimeout(400); await white(now);
    if (name === 'restart') { await now.page.getByRole('button', { name: 'More for girni' }).click(); await now.page.getByRole('button', { name: 'Restart' }).click(); await now.page.getByRole('button', { name: /^Hold/ }).waitFor(); }
    else { now.pcs.mercy.change({ id: 'c1', kind: 'rev', what: 'Home 5G', net: true, seconds_left: 47, state: 'pending', keep_act: 'change.keep_root' }); await now.page.getByRole('button', { name: /^Keep on/ }).waitFor(); }
  },
});
