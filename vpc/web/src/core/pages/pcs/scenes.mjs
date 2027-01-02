// "Your PCs" and the frame of the app with one PC and with many (ui-shell 7.1, 7.2). Behind those of the core in scripts/scenes.mjs.
import { readFileSync } from 'node:fs';
import { button, held, hold, proves, typePin } from '../../../../scripts/hands.mjs';
import { FIVE, listOf, madeUp, pcsTopic, peer, TWENTY } from '../../../../scripts/stagePcs.mjs';
const PCS = ['mercy', 'settings', 'pcs'];
const ADD = [...PCS, 'add'];
const OLD = '2026-11-01.1';
/** The two PCs of the stage, with the hosts under which its page knows them. */
const two = listOf(['mercy', 'girni'], { pcs: JSON.parse(readFileSync(new URL('../../../../../pcs.json', import.meta.url), 'utf8')) });
const now = () => Math.round(Date.now() / 1000);
/** Their topic with something changed. */
const topic = (over) => ({ mercy: { topics: { pcs: pcsTopic(two, two[0], over) } } });
const webhook = 'https://an.other.example/bots/telegram/updates-of-the-whole-office';
const INVITE = { acts: { 'vpc.pc.invite': { sealed: { line: 'vpc-invite-1:made-up', until: now() + 86_400 } } } };
/** A third PC that joined a moment ago. */
const joined = () => pcsTopic(two, two[0], { peers: [peer(two[1]), peer(madeUp('attic'), { since: now() })] });

/** Whether other people use the new PC: the first question of "Add a PC". */
const choose = (page, word) => page.getByRole('tab', { name: word, exact: true }).click();

/** Makes an invitation: the held button and the PIN, as every change of the list of PCs asks. */
async function invite({ page }) {
  await choose(page, 'No');
  await button(page, 'Make an invitation').click();
  await held(page).waitFor();
  await page.waitForTimeout(300);
  await hold(page);
  await page.getByText('for this one step').waitFor();
  await typePin(page);
  await proves(page).click();
  await button(page, 'Show').waitFor();
}
const open = (name) => async ({ page }) => { await page.getByRole('main').getByRole('button', { name: new RegExp(`${name}\\s*●`) }).click(); await page.getByText('Address').first().waitFor(); };

/** Without a `path` it opens on Home, else on that page of the first PC. */
const many = (list, ...path) => ({ door: 'tg', list, page: list[0].name, ...(path.length ? { path: [list[0].name, ...path] } : {}) });

export const scenes = [
  { name: 'pcs', set: { door: 'tg', path: PCS } },
  { name: 'pcs-one', set: { door: 'tg', list: ['mercy'], path: PCS } },
  { name: 'pcs-shared-alone', set: { door: 'tg', list: ['girni'], page: 'girni', path: ['girni', 'settings', 'pcs'] } },
  { name: 'pcs-five', set: many(FIVE, 'settings', 'pcs') },
  { name: 'pcs-twenty', set: many(TWENTY, 'settings', 'pcs') },
  { name: 'pcs-away', set: { door: 'tg', path: PCS, pcs: { girni: { online: false }, ...topic({ peers: [peer(two[1], { online: false, heard: now() - 4000 })] }) } }, wait: 2600 },
  { name: 'pcs-token', set: { door: 'tg', path: PCS, pcs: topic({ bot: { id: 1, username: 'ajays_pc_bot', state: 'token', names: ['mercy', 'girni'], old: ['girni'] } }) } },
  {
    name: 'pcs-foreign', set: {
      door: 'tg', path: PCS,
      pcs: topic({
        bot: { id: 1, username: 'ajays_pc_bot', state: 'foreign', names: ['mercy', 'girni', 'workstation'], old: [] },
        joining: { name: 'attic', until: now() - 60, error: 'The invitation from attic ran out before attic answered. Make a new one.' },
      }),
    },
  },
  {
    name: 'pcs-claim', set: { door: 'tg', path: PCS, pcs: topic({ peers: [peer(two[1], { claims_alone: true, old_token: true })] }) },
  },
  { name: 'pcs-older', set: { door: 'tg', path: PCS, pcs: { girni: { build: OLD }, ...topic({ peers: [peer(two[1], { build: OLD, outdated: 'that' })] }) } }, do: open('girni') },
  { name: 'pcs-sheet', set: { door: 'tg', path: PCS }, do: open('girni') },
  {
    name: 'pcs-new-token', set: { door: 'tg', path: PCS, pcs: { mercy: { acts: { 'vpc.bot.check': { id: 2, username: 'a_second_bot', name: 'Second', webhook, same: false, started: false } } } } },
    do: async ({ page }) => {
      await button(page, 'New token').click();
      await page.getByLabel('Token of the bot').fill('123:made-up');
      await button(page, 'Check').click();
      await page.getByRole('button', { name: 'Set it' }).waitFor();
    },
  },
  { name: 'pcs-add', set: { door: 'tg', path: ADD }, do: async ({ page }) => { await choose(page, 'No'); } },
  { name: 'pcs-add-shared', set: { door: 'tg', path: ADD }, do: async ({ page }) => { await choose(page, 'Yes'); } },
  { name: 'pcs-add-elsewhere', set: { door: 'tg', page: 'girni', path: ['girni', 'settings', 'pcs', 'add'] } },
  { name: 'pcs-invite', set: { door: 'tg', path: ADD, pcs: { mercy: INVITE } }, do: invite },
  { name: 'pcs-invite-made', set: { door: 'tg', path: ADD, pcs: topic({ invite: { until: now() + 80_000 } }) }, do: async ({ page }) => { await choose(page, 'No'); await page.getByText(/not used yet/).waitFor(); } },
  {
    name: 'pcs-invite-used', set: { door: 'tg', path: ADD, pcs: { mercy: { ...INVITE, topics: { pcs: (fake) => (fake.joined ? joined() : pcsTopic(two, two[0])) } } } },
    do: async (stage) => {
      await invite(stage);
      stage.pcs.mercy.joined = true;
      await stage.page.getByText('attic joined.').waitFor();
    },
  },
  {
    name: 'pcs-invite-void', set: { door: 'tg', path: ADD, pcs: { mercy: INVITE } },
    do: async (stage) => {
      await invite(stage);
      await button(stage.page, 'Cancel the invitation').click();
      await button(stage.page, 'Make an invitation').waitFor();
    },
  },
  // The frame of the app with one PC, with three, and with five of which two have the same letter.
  { name: 'home-one', set: { door: 'tg', list: ['mercy'] } },
  { name: 'home-one-shared', set: { door: 'tg', list: ['girni'], page: 'girni' } },
  { name: 'home-one-shared-browser', set: { list: ['girni'], page: 'girni' } },
  { name: 'home-three', set: { door: 'tg', list: ['mercy', 'girni', madeUp('a-machine-with-20ch')] } },
  { name: 'home-five', set: many(FIVE) },
  { name: 'header-five', set: many(FIVE, 'settings') },  { name: 'home-bot-trouble', set: { door: 'tg', pcs: topic({ bot: { id: 1, username: 'ajays_pc_bot', state: 'webhook', webhook, names: ['mercy', 'girni'], old: [] } }) } },
  { name: 'home-older', set: { door: 'tg', pcs: { girni: { build: OLD } } } },
  { name: 'home-no-network', set: { door: 'tg', pcs: { mercy: { caps: { nm: false } } } } },
  { name: 'home-no-desktop', set: { door: 'tg', pcs: { mercy: { caps: { desktop: false, gnome: false } } } } },
  { name: 'no-desktop-page', set: { door: 'tg', path: ['mercy', 'screen'], pcs: { mercy: { caps: { desktop: false, gnome: false } } } } },
  { name: 'home-looks', set: { pcs: { mercy: { looks: true }, girni: { paired: false } } } },
];
