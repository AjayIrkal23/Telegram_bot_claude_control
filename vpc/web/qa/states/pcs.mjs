// Home and "Your PCs" in every state that can be. The scenes stand in scripts/scenes.mjs and what it gathers; `only` names those of this area.
import { readFileSync } from 'node:fs';
import { button, hold, proves, typePin } from '../../scripts/hands.mjs';
import { listOf, pcsTopic, peer } from '../../scripts/stagePcs.mjs';
import { finger, opened as openedBare, whole } from './login.mjs';

const HOME = [
  'home', 'home-locked', 'home-telegram-locked', 'home-girni-off', 'home-both-off', 'home-girni-new', 'home-girni-absent', 'home-of-girni', 'home-went-off', 'home-more',
  'home-full', 'home-job', 'home-one', 'home-one-shared', 'home-three', 'home-five', 'home-bot-trouble', 'home-older', 'home-no-network', 'home-no-desktop', 'home-looks',
  'windows', 'change-timed', 'away',
];
const PCS = [
  'pcs', 'pcs-one', 'pcs-shared-alone', 'pcs-five', 'pcs-away', 'pcs-token', 'pcs-foreign', 'pcs-claim', 'pcs-older', 'pcs-sheet', 'pcs-new-token', 'pcs-add', 'pcs-add-shared', 'pcs-add-elsewhere',
  'pcs-invite', 'pcs-invite-made', 'pcs-invite-used', 'pcs-invite-void',
];
export const only = [...HOME, ...PCS];

/** The file that the installer is. */
export const answers = {
  'files.download': { url: '/dl/x', name: 'vpc_2026.12.24_amd64.deb', id: 'd1' },
};

export const impossible = {
  'home:empty': 'at least the PC that delivers the page stands on it (home-one)',
  'pcs:no-desktop': 'the page shows nothing of a desktop: the list, the invitation and the bot are the same without one',
};

const PATH = ['mercy', 'settings', 'pcs'];
const WEB = { user: 'ajay', password: 'correct horse battery staple' };
export const two = listOf(['mercy', 'girni'], { pcs: JSON.parse(readFileSync(new URL('../../../pcs.json', import.meta.url), 'utf8')) });
const FOUND = { id: 1, username: 'ajays_pc_bot', name: 'My PCs', webhook: null, same: true, started: true };
/** A topic that the PC cannot read. */
const fails = (topic) => async (page, { pcs, settle }) => {
  for (const fake of Object.values(pcs)) {
    const sub = fake.heard.findLast((message) => message.t === 'sub' && message.topic === topic);
    if (sub) fake.send({ t: 'res', id: sub.id, ok: false, code: 'failed', msg: 'The list of PCs could not be read on mercy.' });
  }
  await settle();
};
const opened = (set, then, wait = 600) => openedBare({ door: 'tg', ...set }, then, wait);
/** Locked at first: the fingerprint is switched on, so that the hold alone answers the questions about the list of PCs. */
const byFinger = (path, over, then = async () => {}) => opened({ path, pcs: { mercy: { unlocked: false, ...over } } }, async (page, world) => { await finger(page); await then(page, world); });
const row = (page) => page.getByRole('main').getByRole('button', { name: /girni\s*●/ });
/** The PC comes back with another version of the protocol. */
const newer = (fake) => {
  const { accept } = fake;
  fake.accept = function second(out, ...rest) { return accept.call(this, (text) => out(text.replace('"t":"hello","v":1', '"t":"hello","v":2')), ...rest); };
  fake.drop();
};

export function states(from) {
  return whole(['pcs:finger', 'pcs:alone', 'pcs:paste'], {
    'home:filled': from('home'),
    'home:loading': opened({ pcs: { mercy: { topics: { live: undefined, slow: undefined, terms: undefined } }, girni: { topics: { live: undefined, slow: undefined, terms: undefined } } } }),
    'home:error': opened({ pcs: { mercy: { topics: { live: undefined } }, girni: { topics: { live: undefined } } } }, fails('live')),
    'home:offline': from('home-both-off'),
    'home:locked': from('home-telegram-locked'),
    'home:shared': from('home-one-shared'),
    'home:no-desktop': from('home-no-desktop'),
    'pcs:filled': from('pcs'),
    'pcs:loading': opened({ path: PATH, pcs: { mercy: { topics: { pcs: undefined } } } }),
    'pcs:empty': from('pcs-one'),
    'pcs:error': opened({ path: PATH, pcs: { mercy: { topics: { pcs: undefined } } } }, fails('pcs')),
    'pcs:offline': opened({ path: PATH }, async (page, { pcs, settle }) => { pcs.mercy.online = false; pcs.mercy.drop(); await settle(); await page.waitForTimeout(2200); }),
    'pcs:locked': opened({ path: PATH, pcs: { mercy: { unlocked: false } } }),
    'pcs:shared': from('pcs-shared-alone'),
    // What no scene shows, named after what stands there.
    'home:update': opened({ config: { build: '2099-01-01.1', changes: [] } }, async (page, { pcs }) => {
      newer(pcs.girni);
      await page.getByText('This page is too old for girni.').waitFor();
      await button(page, 'Later').click();                               // the dialog about the new version stands over it
    }),
    // The scene "outdated" in a browser. Its button opens a tab of its own, which counts here among the things that Telegram is told.
    'home:other-version': openedBare({ init: 'window.telegramEvents = []; window.open = (url) => { window.telegramEvents.push(url); return null; };' }, async (page, { pcs }) => {
      newer(pcs.girni);
      await page.getByText('do not fit').waitFor();
    }, 600),
    // A PC that can be restarted but not switched off from afar: "Restart" is the last row then.
    'home:restart': opened({}, async (page, { pcs: { mercy }, settle }) => {
      mercy.options.actions = mercy.options.actions.filter(({ id }) => id !== 'power.off');
      mercy.drop();
      await page.waitForTimeout(1500);
      await settle();
      await button(page, 'More for mercy').click();
    }),
    'pcs:finger': byFinger([...PATH, 'add'], { web: WEB, acts: { 'vpc.pc.invite': { sealed: { line: 'vpc-invite-1:made-up', until: 4_000_000_000 } } } },
      (page) => page.getByRole('tab', { name: 'No', exact: true }).click()),
    'pcs:row': byFinger(PATH, {}, async (page) => { await row(page).click(); await button(page, 'Take off the list').waitFor(); }),
    'pcs:told': byFinger(PATH, {}, async (page) => {
      await row(page).click();
      await button(page, 'Take off the list').click();
      await page.waitForTimeout(400);
      await hold(page);
      if (!await page.evaluate(() => /Android|iPhone/.test(navigator.userAgent))) { await page.getByText('for this one step').waitFor(); await typePin(page); await proves(page).click(); }
      await page.getByRole('heading', { name: 'girni is off the list' }).waitFor();
    }),
    'pcs:alone': byFinger(PATH, { topics: { pcs: pcsTopic(two, two[0], { peers: [peer(two[1], { claims_alone: true })] }) } }),
    'pcs:same-bot': byFinger(PATH, { acts: { 'vpc.bot.check': FOUND } }, async (page) => {
      await button(page, 'New token').click();
      await page.getByLabel('Token of the bot').fill('123:made-up');
      await button(page, 'Check').click();
      await button(page, 'Set it').waitFor();
    }),
    'pcs:paste': openedBare({ path: PATH, init: "navigator.clipboard.readText = async () => '123:made-up';" }, async (page) => {
      await button(page, 'New token').click();
      await button(page, 'Paste').waitFor();
    }, 600),
  });
}
