// Every page and state of the terminals for fit.mjs and look.mjs. The PC's side of /ws/term is played here, with what real programs print.
import { readFileSync } from 'node:fs';

const HOME = '/home/mercy';
const now = () => Math.round(Date.now() / 1000);
// `created` is read when the list is sent, so that "opened 12 min ago" stands in every picture of a run, and a picture that did not change keeps its verdict.
const row = (id, title, { age = 720, ...more } = {}) => ({ id, title, root: false, folder: `${HOME}/CODE_FILES/face_detect`, command: 'zsh', get created() { return now() - age; }, dead: false, status: null, viewers: 0, ...more });
const ROWS = [
  row('t00000001', 'build', { command: 'node' }), row('t00000002', 'journalctl', { root: true, folder: '/var/log', command: 'journalctl', age: 7200 }),
  row('t00000003', 'notes', { folder: HOME, command: 'vim' }), row('t00000004', 'tests', { dead: true, status: 1, command: '' }),
];
const LONG = [
  row('t00000001', 'Migration of the recording server to the new database', { command: 'python3', folder: `${HOME}/CODE_FILES/DOCKETRUN_NVR_LAUNCHER/services/recording/migrations` }),
  row('t00000002', 'A_name_without_any_space_that_is_longer_than_every_phone', { root: true, folder: '/var/lib/docker/overlay2/0a1b2c3d4e5f60718293a4b5c6d7e8f9/merged', command: 'a-program-with-a-long-name' }),
  ...Array.from({ length: 6 }, (_, i) => row(`t0000001${i}`, `worker ${i + 1}`, { age: 86400 * i })),
];
const FOLDERS = { home: HOME, recent: [`${HOME}/CODE_FILES/face_detect`, `${HOME}/CODE_FILES/rokotoko/server`, '/var/log', '/etc'],
  projects: ['agentic-mercy', 'face_detect', 'PPL_COUNT', 'rokotoko', 'SLR_VIDEOS', 'TokenEconomizer'].map((name) => ({ name, path: `${HOME}/CODE_FILES/${name}` })) };
const unread = { 'term.folders': () => { throw { code: 'failed', msg: 'The disk answers with an error, and says why in a long line of its own words.', extra: {} }; } };

const E = '\x1b[';
export const SHELL = [
  `${E}1;32mmercy@mercy${E}0m:${E}1;34m~/CODE_FILES/face_detect${E}0m$ npm test`, '', '> vitest run', '', ` ${E}32m✓${E}0m src/guard.test.ts ${E}2m(14 tests)${E}0m`, ` ${E}31m✗${E}0m src/app.test.ts ${E}2m(28 tests)${E}0m`,
  `   ${E}31mAssertionError${E}0m: expected 2 to be 3`, `   at ${E}4msrc/app.ts:42:7${E}0m`, '', `${E}42;30m PASS ${E}0m 41  ${E}41;37m FAIL ${E}0m 1`, 'ä 你好 😀 ┌──┬──┐ ├──┼──┤ └──┴──┘ ░▒▓█', 'https://vitest.dev/guide', '',
  `${E}1;32mmercy@mercy${E}0m:${E}1;34m~/CODE_FILES/face_detect${E}0m$ `,
].join('\r\n');
/** Claude Code itself, recorded with an empty home folder: what a viewer of 100 columns got, and one of a phone. */
const recorded = (name) => readFileSync(new URL(`../../../../tests/data/term_files/${name}.bin`, import.meta.url));
export const [CLAUDE, CLAUDE_PHONE] = [recorded('claude_code'), recorded('claude_code_phone')];
const HISTORY = Array.from({ length: 400 }, (_, i) => (i % 25 === 0 ? `mercy@mercy:~/CODE_FILES/face_detect$ npm run step-${i}` : `${String(i).padStart(4)}  the quick brown fox jumps over the lazy dog${i % 60 === 7 ? ' Error: the camera did not answer within 30 seconds, tried 3 times' : ''}`))
  .concat('mercy@mercy:~/CODE_FILES/face_detect$').join('\n');
const STATE = { t: 'state', alternate_on: false, mouse: false, command: 'bash', folder: `${HOME}/CODE_FILES/face_detect`, dead: false, status: null };

/** The PC's side: answers a ticket, draws `shows`, says `state`, and gives every key to `keys`. */
export async function pc(page, { shows = SHELL, title = 'build', state = {}, after = [], keys, ends } = {}) {
  await page.routeWebSocket(/\/ws\/term$/, (socket) => {
    socket.onMessage((message) => {
      if (typeof message !== 'string') { keys?.(Buffer.from(message), socket); return; }
      const said = JSON.parse(message);
      if (!said.ticket) return;
      socket.send(JSON.stringify({ t: 'ok', id: 't', title, root: false }));
      socket.send(Buffer.from(shows));
      socket.send(JSON.stringify({ ...STATE, ...state }));
      (said.ticket === ends ? [...after, { t: 'exit', status: 0 }] : after).forEach((more) => socket.send(JSON.stringify(more)));
    });
  });
}
export const go = (page, path) => page.evaluate((to) => { window.dispatchEvent(new PopStateEvent('popstate', { state: { path: to, depth: 1 } })); }, path);
const button = (page, name) => page.getByRole('button', { name, exact: true });
const acts = (more = {}) => ({
  'term.attach': { ticket: 'T' }, 'term.root.attach': { ticket: 'T' }, 'term.folders': FOLDERS, 'term.history': { text: HISTORY }, 'term.root.history': { text: HISTORY },
  'files.stat': { path: `${HOME}/CODE_FILES/face_detect/src/app.ts`, type: 'file', size: 18432 }, ...more,
});

// With a start: without it the page of Claude, which the More sheet leads to, says "since Invalid Date".
const CLAUDE_ROW = { key: '0123456789', label: 'face_detect', folder: `${HOME}/CODE_FILES/face_detect`, dead: false, stopping: false, since: 1_766_700_000, url: 'https://claude.ai/code/session_1' };

/** `id` opens one terminal; `then` clicks on from there. */
const scene = (name, { id, rows = ROWS, set = {}, answers, then, wait, name: pcName = 'mercy', more = {}, ...how } = {}) => ({
  name, wait,
  set: {
    door: 'tg', path: [pcName, 'overview'], ...set,
    pcs: { ...set.pcs, [pcName]: { topics: { terms: { rows }, claude: { rows: [CLAUDE_ROW] } }, acts: acts(answers), ...more } },
  },
  do: async (stage) => {
    const { page } = stage;
    await pc(page, how);
    await go(page, [pcName, 'terminal', ...(id ? [id] : [])]);
    if (id) { await page.locator('.xterm-screen').first().waitFor({ state: 'attached' }); await page.waitForTimeout(250); }
    await then?.(stage);
  },
});
const one = (name, more = {}) => scene(name, { id: 't00000001', ...more });
const phone = { set: { size: 'phone' } };
const desk = { set: { size: 'desk', door: 'web' } };
const more = (page) => button(page, 'More').first().click();
/** A finger or the mouse on the first line of the picture, a few letters in: what stands there is a path or an address. It draws with and without the graphics card. */
const firstLine = async ({ page }) => {
  const { x, y } = await page.locator('.xterm-screen').first().boundingBox();
  if (await page.evaluate(() => navigator.maxTouchPoints > 0)) await page.touchscreen.tap(x + 60, y + 8);
  else { await page.mouse.move(x + 60, y + 8); await page.waitForTimeout(200); await page.mouse.click(x + 60, y + 8); }
  await page.getByRole('dialog').waitFor();
  await page.waitForTimeout(400);                                            // until the sheet has risen
};
const PATH = 'src/areas/ಕನ್ನಡ/a-very-long-file-name_that-goes-on-and-on.test.ts:42:7\r\nmercy@mercy:~/CODE_FILES/face_detect$ ';
const SPACED = '"./src/отчёт/notes of today (draft) [2].md" is new\r\nmercy@mercy:~/CODE_FILES/face_detect$ ';
const copies = (text) => `${SHELL}\x1b]52;c;${Buffer.from(text).toString('base64')}\x07`;

export const scenes = [
  scene('list'), scene('list-empty', { rows: [] }), scene('list-long', { rows: LONG }),
  scene('list-loading', { more: { topics: {} }, wait: 700 }),
  scene('list-error', { more: { topics: {} }, then: async ({ page, pcs }) => {
    const asked = () => pcs.mercy.heard.filter(({ t, topic }) => t === 'sub' && topic === 'terms');
    for (let waited = 0; !asked().length && waited < 10_000; waited += 100) await page.waitForTimeout(100);
    for (const { id } of asked()) pcs.mercy.send({ t: 'res', id, ok: false, code: 'failed', msg: 'The terminal does not answer.', extra: {} });
    await page.getByText('The terminal does not answer.').waitFor();
  } }),
  scene('list-folders-error', { answers: unread }),
  scene('new-folders-error', { ...phone, answers: unread, then: async ({ page }) => {
    await button(page, 'New terminal').first().click(); await page.getByRole('dialog').getByRole('button', { name: 'Try again' }).waitFor();
    await page.waitForTimeout(400);                                        // until the sheet has risen: it was measured on its way
  } }),
  scene('list-locked', { more: { unlocked: false } }),
  scene('list-offline', { wait: 2600, then: async ({ page, pcs }) => { await page.waitForTimeout(400); pcs.mercy.online = false; pcs.mercy.drop(); } }),
  scene('list-windows', { rows: [row('t00000001', 'build', { root: true, folder: 'C:\\Users\\x\\code\\face_detect', command: 'pwsh' })], more: { system: 'windows' }, set: { size: 'phone' } }),
  scene('new', { ...phone, then: async ({ page }) => { await button(page, 'New terminal').first().click(); await page.getByLabel('Folder').waitFor(); } }),
  scene('new-as-root', { ...phone, then: async ({ page }) => { await button(page, 'As root').first().click(); await page.getByLabel('Folder').fill('ro'); } }),
  one('shell'), one('shell-root', { id: 't00000002' }), one('shell-girni', { name: 'girni' }),
  scene('list-girni', { name: 'girni' }), scene('list-server', { more: { caps: { desktop: false, gnome: false } } }),
  one('claude', { shows: CLAUDE, title: 'face_detect', id: 'c0123456789', set: { size: 'desk' } }), one('claude-phone', { shows: CLAUDE_PHONE, title: 'face_detect', id: 'c0123456789', set: { size: 'phone' } }),
  // What a program printed and he taps, or what it put into the clipboard.
  one('path', { shows: PATH, then: firstLine }),
  one('path-spaces', { shows: SPACED, then: firstLine }),
  one('path-gone', { shows: PATH, then: firstLine, answers: { 'files.stat': () => { throw { code: 'not_found', msg: 'No such file.', extra: {} }; } } }),
  one('link', { shows: 'https://vitest.dev/guide/browser/interactivity-api.html?very=long&and=longer\r\nmercy$ ', then: firstLine }),
  one('copied', { shows: copies('git log --oneline --since=yesterday --all\nnpm test && npm run build'), then: async ({ page }) => { await page.getByRole('dialog').waitFor(); await page.waitForTimeout(400); } }),
  one('shell-long-name', { rows: LONG }),
  one('ended', { state: { dead: true, status: 1, command: '' }, after: [{ t: 'exit', status: 1 }] }),
  one('refused', { answers: { 'term.attach': () => { throw { code: 'failed', msg: 'tmux does not start on mercy. Its folder /tmp/tmux-1000 belongs to somebody else, and says so in a long line.', extra: {} }; } } }),
  // The one beside has ended while they stood side by side: it says so, with its own way back. Ahead of `gone`, whose button looks alike.
  scene('desk-split-gone', { ...desk, id: 't00000001', ends: 't00000003', answers: { 'term.attach': ({ id }) => ({ ticket: id }) }, then: async ({ page }) => {
    await button(page, 'Split').click(); await page.getByText('notes').last().click(); await page.getByText('It has ended.').waitFor();
  } }),
  one('gone', { after: [{ t: 'exit', status: 0 }] }),
  one('away', { wait: 1800, then: async ({ page, pcs }) => { pcs.mercy.online = false; pcs.mercy.drop(); await page.waitForTimeout(300); } }),
  one('locked', { then: async ({ pcs }) => { pcs.mercy.lock(); } }),
  // Locked while the list, the tabs and a split stand open: none of them may name a terminal any more.
  scene('desk-locked', { ...desk, id: 't00000001', then: async ({ page, pcs }) => {
    await button(page, 'List of all terminals').click(); await button(page, 'Split').click(); pcs.mercy.lock(); await page.getByRole('dialog').waitFor();
    await page.waitForTimeout(400);
  } }),
  one('keys', { ...phone, then: async ({ page }) => { await button(page, 'Type key by key').click(); await button(page, 'Control for the next key').click(); } }),
  one('line-of-many', { ...phone, then: async ({ page }) => { await page.getByLabel('Command for build').fill('docker compose -f compose.yaml up -d --build && docker compose logs -f server\nnpm test'); } }),
  one('change-waits', { then: async ({ page, pcs }) => {
    // The question of the core stands below a page that covers the window: it may hide neither the line nor the keys.
    await page.getByLabel('Command for build').or(page.locator('.xterm-screen')).first().click();
    pcs.mercy.change({ id: 'c1', kind: 'rev', what: 'DNS of Home 5G', net: true, seconds_left: 47, state: 'pending', keep_act: 'change.keep_root' });
    await page.locator('[data-bars]').waitFor();                              // its buttons are Telegram's own here; check.mjs has them in the page
  } }),
  one('history', { then: async ({ page }) => { await button(page, 'History').first().click(); await page.getByRole('log').waitFor(); } }),
  one('history-find', { then: async ({ page }) => { await button(page, 'History').first().click(); await page.getByLabel('Find in build').fill('error'); await page.locator('mark[data-now]').waitFor(); } }),
  one('history-running', { state: { command: 'node' }, then: async ({ page }) => { await button(page, 'History').first().click(); await page.getByRole('log').waitFor(); } }),
  one('paste', { then: async ({ page }) => { await more(page); await page.getByRole('button', { name: 'Paste', exact: true }).last().click(); await page.getByLabel('Text to paste').fill('cd ~/CODE_FILES/face_detect\nnpm ci\nnpm test'); } }),
  one('commands', {
    more: { prefs: { 'term.cmd.all': [{ name: 'Everything that is new', text: 'git log --oneline --since=yesterday --all' }, { name: 'df -h', text: 'df -h' }] }, topics: { terms: { rows: ROWS } } },
    then: async ({ page }) => { await more(page); await page.getByRole('button', { name: 'Commands', exact: true }).last().click(); await page.getByRole('tab', { name: 'Everywhere' }).click(); },
  }),
  one('command-new', { then: async ({ page }) => { await more(page); await page.getByRole('button', { name: 'Commands', exact: true }).last().click(); await button(page, 'Save one').click(); } }),
  one('more', { then: async ({ page }) => { await more(page); await page.getByLabel('Name').waitFor(); } }),
  one('key-row', { ...phone, then: async ({ page }) => { await more(page); await page.getByRole('button', { name: 'Key row' }).click(); } }),
  scene('desk-list', { ...desk, id: 't00000001', then: async ({ page }) => { await button(page, 'List of all terminals').click(); } }),
  scene('desk-split', { ...desk, id: 't00000001', then: async ({ page }) => {
    await button(page, 'Split').click(); await page.getByText('notes').last().click(); await page.locator('.xterm-screen').nth(1).waitFor();
  } }),
  scene('desk-both', { ...desk, set: { ...desk.set, pcs: { girni: { topics: { terms: { rows: ROWS } }, acts: acts() } } }, id: 't00000001', then: async ({ page }) => {
    await button(page, 'Split').click(); await page.getByRole('tab', { name: 'girni' }).click(); await page.getByText('build').last().click();
    await page.locator('.xterm-screen').nth(1).waitFor(); await button(page, 'One above the other').click();
  } }),
  scene('desk-choose', { ...desk, id: 't00000001', then: async ({ page }) => { await button(page, 'Split').click(); } }),
];
