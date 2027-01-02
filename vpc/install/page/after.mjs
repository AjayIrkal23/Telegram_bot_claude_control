// The states of the setup after the questions (vpc/web/qa/states/setup.mjs has those of the questions): the summary, the
// run, how it ended (what went wrong: trouble.mjs), and a PC that is set up (its removal: removal.mjs). Not shipped.
import { to } from '../../web/qa/steps/setup.mjs';
import { removal } from './removal.mjs';
import { at, HIS, his, ran, s, same } from './state.mjs';
import { trouble } from './trouble.mjs';

const installed = (m) => m.has(/^(Install|Update)$/);
const NEW = { build: '2026-12-28.1' };
const DNS = ['pc-k3v9  A  203.0.113.7', 'pc-k3v9  CAA  0 issue "letsencrypt.org; validationmethods=tls-alpn-01; '
  + 'accounturi=https://acme-v02.api.letsencrypt.org/acme/acct/1234567890"']
  .map((one) => ({ text: `At your DNS, add both lines: ${one}`, copy: one }));

const summary = [
  s('summary', his, at('summary', HIS, installed), { way: true }),
  s('summary-packages', his, at('summary', HIS, async (m) => {
    await installed(m);
    await m.press('Show Packages');
  }), { way: true }),
  s('summary-token', 'new', at('summary', { pin: null }, installed)),
  s('summary-bot', 'new', at('summary', { server: null }, installed)),
  s('summary-invite', 'new', at('summary', { invite: '$invite', shared: /No, only me/, bot: /The same bot as/ }, installed)),
  s('summary-password', { ...his, ask: 60 }, at('summary', HIS, async (m) => {
    await installed(m);
    await m.press('Install');
    await m.says('Waiting for your password');
  }), { way: true, look: true }),
  s('summary-terminal', { ...his, ask: 60, terminal: true }, at('summary', HIS, async (m) => {
    await installed(m);
    await m.press('Install');
    await m.says('terminal window');
  }), { look: true }),
  s('summary-refused', { ...his, refuses: 'PASSWORD' }, at('summary', HIS, async (m) => {
    await installed(m);
    await m.press('Install');
    await m.says('Without the administrator');
  }), { way: true }),
  s('summary-other', { ...his, refuses: 'BUSY' }, at('summary', HIS, async (m) => {
    await installed(m);
    await m.press('Install');
    await m.says('Another setup is running');
  })),
  s('summary-planned', { scene: 'last', ...NEW, planned: 'A restart is planned at 14:05. Cancel it first.' }, async (m) => {
    await m.menu('Update to');
    await m.says('A restart is planned');
  }),
  s('summary-busy', { scene: 'last', ...NEW, stops: ['2 downloads', "the screen on Ajay's phone"] }, async (m) => {
    await m.menu('Update to');
    await m.has('Update anyway');
  }),
  s('summary-waits', { scene: 'last', ...NEW, stops: ['2 downloads'] }, async (m) => {
    await m.menu('Update to');
    await m.press('Wait');
    await m.says('Waiting until they are done');
  }),
  s('summary-waited', { scene: 'last', ...NEW, stops: ['2 downloads'] }, async (m) => {
    await m.menu('Update to');
    await m.press('Wait');
    await m.tell('do free');
    await m.has('Update');
  }),
  s('summary-change', 'set', async (m) => {
    await m.menu('Name');
    await m.on('name');
    await to(m, 'summary');
    await installed(m);
  }),
];

const again = (scene, more) => ({ scene, again: 'new', ...more });
const run = [
  s('run', his, at('run', HIS, (m) => m.page.locator('.running').waitFor()), { way: true }),
  ran('run-stop', {}, (m) => m.press('Stop'), { way: true }),
  ran('run-stopping', {}, async (m) => {
    await m.press('Stop');
    await m.page.locator('button.danger').click();
    await m.sees('Stopping after this step');
  }),
  ran('run-apt', { line: 'Another program is installing packages. Waiting until it is done …' }),
  ran('run-network', { line: 'This PC has no network. Waiting until 14:35.' }),
  s('run-pin', 'broken', async (m) => {
    await m.press('Go on');
    await m.on('run');
    await m.tell('do asks pin');
    await m.has('Show Type the PIN again');
  }),
  s('run-pin-given', 'broken', async (m) => {
    await m.press('Go on');
    await m.on('run');
    await m.tell('do asks pin');
    await m.type('Type the PIN again', '$pin');
    await m.page.keyboard.press('Enter');
    await m.page.locator('#f-asked').waitFor({ state: 'detached' });
  }),
];

const web = { how: 'new', user: 'ajay', password: 'x' };
const ended = (id, scene, more, then, extra) => s(id, { ...again(scene), ends: 'ok', ...more }, async (m) => {
  await m.on('end');
  await m.page.waitForFunction(() => {             // what is left for him comes last
    const { innerText } = document.querySelector('main');
    return !innerText.includes('trying') && /What is left for you|The app is not set up here/.test(innerText);
  });
  await then?.(m);
}, extra);
const qr = (m) => m.page.locator('svg.qr').waitFor();
const end = [
  ended('end', 'bot', {}, qr, { way: true }),
  ended('end-public', 'bot', { answers: { login: web, pin: 'x' }, dns: DNS, names: ['mercy', 'laptop'] }, qr),
  s('end-tries', { ...again('bot'), ends: 'ok', tests: 'running' }, (m) => m.sees('trying'), { look: true }),
  ended('end-waits', 'bot', { tests: 'waits' }, qr), ended('end-fails', 'bot', { tests: 'fails' }, qr),
  ended('end-more', 'alone', { tests: 'more', answers: { bot: { token: 'x' }, folders: ['/home/docketrun'] } }, qr),
  ...['third', 'fourth', 'fifth'].map((one) => ended(`end-${one}`, 'bot', { tests: one }, qr)),
  ended('end-copied', 'bot', {}, async (m) => {
    await m.press('Copy the code');
    await m.has('Copied');
    await m.has('Copy the code');
  }, { look: true }),
  ended('end-bot', 'bot', { answers: { server: { no_address: true } }, names: ['mercy'] }),
  ended('end-test', 'test', { again: 'check', staging: true }, null, { way: true }),
  ended('end-phone', 'bot', { phones: [{ id: 'd1', label: 'Ajay' }], answers: { login: web } }),
  ended('end-invited', 'bot', { phones: [{ id: 'd1', label: 'Ajay' }], answers: { invite: '$invite', login: { how: 'join' } } }),
  ended('end-peer', 'bot', { joining: { until: 1798300000 }, answers: { invite: '$invite' } }, qr),
  ended('end-code', 'bot', { lasts: 2 }, (m) => m.sees('This code has ended')),
];

const later = [
  s('menu', { scene: 'set', ...NEW }, (m) => m.on('menu'), { way: true }), s('menu-all', { scene: 'all', ...NEW }, (m) => m.on('menu')),
  s('menu-bot', 'botonly', (m) => m.on('menu')), s('menu-test', 'test', (m) => m.on('menu'), { way: true }),
  s('menu-last', { scene: 'last', ...NEW }, (m) => m.on('menu')),        // the only one that offers the old bot again
  ...removal,
  s('closed', 'bot', at('start', {}, async (m) => {
    await m.press('Start');
    await m.on('invite');
    await m.tell('do stranger');
    await m.next();
    await m.on('closed');
  }), { look: true }),
  ended('closed-end', 'bot', {}, async (m) => {
    await m.press('Close');
    await m.on('closed');
  }, { look: true }),
  s('closed-taken', 'bot', async (m) => {
    await m.on('start');
    const url = m.page.url();
    await m.page.context().clearCookies();
    await m.page.goto(url);
    await m.on('closed');
  }, { look: true }),
];

export const after = [...summary, ...run, ...end, ...trouble, ...later];
