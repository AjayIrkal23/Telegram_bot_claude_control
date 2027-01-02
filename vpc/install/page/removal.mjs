// A removal: the page before it, holding the button, how it fails and what the end says (after.mjs joins it). Not shipped.
import { failed, s } from './state.mjs';

const remove = (then) => async (m) => {
  await m.menu('Remove');
  await m.on('remove');
  await then?.(m);
};
const removed = (id, scene) => s(id, scene, remove(async (m) => {
  await m.page.locator('button.danger').click({ delay: 1200 });
  await m.on('run');
  await m.tell('do ok');
  await m.on('removed');
}));

export const removal = [
  s('remove', 'set', remove()), s('remove-all', 'all', remove()),
  s('remove-purge', 'set', remove(async (m) => {
    await m.tick(/Also delete/);
    await m.sees('and the list of transfers');
  })),
  s('remove-short', 'set', remove(async (m) => {     // let go too early
    await m.page.locator('button.danger').click();
    await m.says('Hold the button');
  })),
  s('remove-reader', 'set', remove(async (m) => {    // a screen reader presses without holding: the second time counts
    await m.page.locator('button.danger').evaluate((one) => one.click());
    await m.has('Remove: press again');
  })),
  s('remove-read', 'set', remove(async (m) => {
    for (let press = 0; press < 2; press += 1) await m.page.locator('button.danger').evaluate((one) => one.click());
    await m.on('run');
  }), { look: true }),
  s('remove-failed', 'set', remove(async (m) => {
    await m.page.locator('button.danger').click({ delay: 1200 });
    await m.on('run');
    await failed(m, 'Reading your units again.', null);             // a removal only goes on: nothing is put back
  })),
  removed('removed', 'set'), removed('removed-all', 'all'), removed('removed-last', 'last'),
  // What the old bot does at the end of a removal (installed.removed), by what it did before the setup.
  removed('removed-quiet', { scene: 'last', facts: { old_bot_was: { enabled: true, active: false } } }),
  removed('removed-off', { scene: 'last', facts: { old_bot_was: { enabled: false, active: false } } }),
  removed('removed-no-start', { scene: 'last', broke: 'Starting your old bot',      // ours runs, so the start is planned
    facts: { bot: { folder: '/opt/vpc', unit: 'claude-rc-bot' } } }),
  // and by what systemd says afterwards, when that is not what it had (`bot`)
  removed('removed-runs', { scene: 'last', facts: { old_bot_was: { enabled: false, active: false } },
    bot: { enabled: true, active: true } }),
  removed('removed-dead', { scene: 'last', bot: { enabled: true, active: false } }),
];
