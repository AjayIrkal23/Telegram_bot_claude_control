// The page Claude in every state, with the longest texts that can come (ui-shell.md 2.1).
import { sayYes } from '../../../scripts/scenes.mjs';
const HOME = '/home/mercy/CODE_FILES';
const now = () => Math.round(Date.now() / 1000);
const KEYS = ['a1b2c3d4e5', 'b2c3d4e5f6', 'c3d4e5f6a7', 'd4e5f6a7b8'];
const LONG = 'A_name_without_any_space_that_is_longer_than_the_width_of_every_phone_there_is';
const row = (i, label, dead = false, folder = `${HOME}/${label}`) => ({
  key: KEYS[i], label, folder, dead, stopping: false, since: now() - 9000, url: dead ? null : 'https://claude.ai/code/session_1',
});
const ROWS = [row(0, 'GO_UDP'), row(1, 'Home folder', false, '/home/mercy'), row(2, 'RLIPL', true)];
const NAMES = ['agentic-mercy', 'Backend_KP', 'Channel-JSW-Live', 'DOCKETRUN_EC2', 'DOCKETRUN_NVR_LAUNCHER', 'expense-agent', 'face_detect', 'GO_UDP', 'infra-ai', 'PPL_COUNT', 'RLIPL', 'rms-telegram-control', 'rokotoko', 'SLR_VIDEOS', 'Telegram_bot_claude_control',
  'TokenEconomizer', 'tradingview pair presets', ...Array.from({ length: 30 }, (_, i) => `project-${i + 1}`)];
const TAIL = [
  '●  Update(vpc/agent/claude/running.py)', '   ⎿  Added 12 lines, removed 3 lines', '●  Bash(vpc/.venv/bin/python -m pytest vpc/tests/test_claude_sessions.py -q -rs)', '   ⎿  16 passed in 27.52s',
  '─'.repeat(180), '❯ ', '─'.repeat(180), '  ⏵⏵ bypass permissions on (shift+tab to cycle)   ·   /remote-control is active · Continue here, on your phone, or at https://claude.ai/code/session_01AbCdEfGhIjKlMnOpQrStUv',
].join('\n');
const one = (over = {}) => ({ ...ROWS[0], tail: TAIL, ...over });
const CHATS = [
  { id: 'c1', title: 'Fix the count of people at gate 5', mtime: now() - 1400 }, { id: 'c2', title: 'yes', mtime: now() - 86_400 },
  { id: 'c3', title: `Please look at the recordings of yesterday evening, ${'and then at those of the day before, '.repeat(5)}thanks`, mtime: now() - 86_400 * 40 }, { id: 'c4', title: LONG, mtime: now() - 86_400 * 80 },
];
const project = (over = {}) => ({ label: 'GO_UDP', folder: ROWS[0].folder, session: null, chats: CHATS, ...over });
const ACCOUNT = { claude: 'ajay.with.a.long.address@docketrun.example.com (Max 20x)', github: 'AjayIrkal23' };
const job = (state, result = {}, over = {}) => ({
  id: 'j1', kind: 'claude.open', title: 'Start Claude in GO_UDP', state, progress: state === 'running' ? null : 1, line: 'Waiting for its link.', root: false, started: now() - 6,
  rows: [{ name: 'GO_UDP', chat: null, state: 'starting', ...result }], ...over,
});
const acts = { 'claude.projects': { root: HOME, names: NAMES }, 'claude.project': project(), 'claude.account': ACCOUNT, 'claude.open': { job: 'j1' }, 'claude.stop': { job: 'j2' },
  'claude.login': { url: 'https://claude.com/cai/oauth/authorize?state=1' }, 'github.login': { code: 'AB12-CD34', url: 'https://github.com/login/device' }, 'github.result': () => new Promise(() => {}) };
const topics = { claude: { rows: ROWS }, claude_session: () => one(), jobs: { rows: [] } };

const button = (page, name) => page.getByRole('button', { name, exact: typeof name === 'string' }).first();
const press = async (page, name) => { await button(page, name).click(); await page.waitForTimeout(350); };
const fail = (code, msg, extra = {}) => () => { throw { code, msg, extra }; };

/** `place`: the word behind "claude" in the address; `more` stands over what the PC answers. In Telegram (`tg`) its own popup asks, which no picture shows. */
const scene = (name, place, { then, pc = 'mercy', door = then ? 'web' : 'tg', topics: t = {}, acts: a = {}, set = {}, wait, ...more } = {}) => ({
  name, wait,
  set: { door, path: [pc, 'settings', 'claude', ...(place === undefined ? [] : [place])], pcs: { [pc]: { topics: { ...topics, ...t }, acts: { ...acts, ...a }, ...more } }, ...set },
  do: then && (async (stage) => { await stage.page.waitForTimeout(300); await then(stage); }),
});
const GO = 'project:GO_UDP';
const free = { claude: { rows: [] } };
/** The session is there once he has started it. */
const comes = (pc) => ({ rows: pc.ran.some(({ act }) => act === 'claude.open') ? [ROWS[0]] : [] });
/** From the address to the three steps. */
const login = async ({ page }, email = 'x@y.de') => {
  await press(page, /^(Another account|Log in)$/);
  await page.getByLabel('Email of the account').fill(email);
  await press(page, 'Next');
  await sayYes(page);
  await button(page, 'Open the sign-in page').waitFor();
};
const send = async (stage, email) => {
  await login(stage, email);
  await stage.page.getByLabel('Enter the code').fill('aCode-0123456789abcdef#state-0123456789');
  await press(stage.page, 'Log in');
};
// `at` stands still: it is sent back with the stop of the old sessions, and the visual check reads what was sent.
const code = (over) => ({ 'claude.login_code': { result: 'ok', screen: '', at: 1_766_500_000, running: 0, ...over } });
/** A second folder of the same name: until the PC has said which folder this is, its session may be the other one's. */
const twins = { 'claude.projects': { root: HOME, names: ['GO_UDP', 'old/GO_UDP', ...NAMES.filter((name) => name !== 'GO_UDP')] } };
const github = async ({ page }) => { await press(page, 'Log in anew'); await sayYes(page); await page.waitForTimeout(300); };

export const scenes = [
  scene('list'),
  scene('list-girni-long', undefined, { pc: 'girni', topics: { claude: { rows: [row(0, LONG), row(1, 'GO_UDP'), row(2, 'GO_UDP', false, `/home/docketrun/Documents/${LONG}/GO_UDP`), row(3, LONG, true)] } }, acts: { 'claude.projects': { root: HOME, names: [LONG, 'CODE_FILES/a project with spaces', ...NAMES] } } }),
  scene('list-stopping', undefined, { topics: { claude: { rows: [{ ...ROWS[0], stopping: true }, ...ROWS.slice(1)] } } }),
  scene('list-empty', undefined, { topics: free, acts: { 'claude.projects': { root: `${HOME} and ${HOME}/more`, names: [] }, 'claude.account': { claude: null, github: null } } }),
  scene('list-loading', undefined, { topics: { claude: undefined }, acts: { 'claude.projects': () => new Promise(() => {}), 'claude.account': () => new Promise(() => {}) }, wait: 700 }),
  scene('list-error', undefined, { topics: free, acts: { 'claude.projects': fail('failed', 'mercy could not read the folders of your projects.', { folder: `${HOME}/${LONG}` }), 'claude.account': fail('timeout', 'Claude on mercy did not answer within 20 s.') } }),
  // The list of the folders does not come at all: the kit's page of a fault, with its own "Try again".
  scene('list-error-late', undefined, { topics: free, acts: { 'claude.projects': fail('timeout', 'Claude on mercy did not answer within 20 s.') } }),
  scene('list-search', undefined, { then: async ({ page }) => { await page.getByRole('searchbox').fill('project'); } }),
  scene('list-no-hit', undefined, { then: async ({ page }) => { await page.getByRole('searchbox').fill('nothing like it'); } }),
  scene('list-offline', undefined, { wait: 2200, then: async ({ pcs }) => { pcs.mercy.online = false; pcs.mercy.drop(); } }),
  scene('list-locked', undefined, { unlocked: false, then: async ({ page }) => { await button(page, 'Close').click().catch(() => {}); }, wait: 600 }),
  scene('project', GO, { topics: free }),
  scene('project-long', `project:${LONG}`, { topics: free, acts: { 'claude.project': project({ label: LONG, folder: `${HOME}/${LONG}/${LONG}` }) } }),
  scene('project-new', GO, { topics: free, acts: { 'claude.project': project({ chats: [] }) } }),
  scene('project-loading', GO, { topics: free, acts: { 'claude.project': () => new Promise(() => {}) }, wait: 700 }),
  scene('project-gone', GO, { topics: free, acts: { 'claude.project': fail('not_found', 'There is no such project on mercy any more.') } }),
  scene('project-starting', GO, { topics: { ...free, jobs: () => ({ rows: [job('running')] }) }, wait: 1500 }),
  scene('project-starting-shows', GO, { topics: { claude: () => ({ rows: [{ ...ROWS[0], since: now() }] }), claude_session: () => one({ url: null, tail: `Trust ${HOME}/GO_UDP? [y/N]` }), jobs: () => ({ rows: [job('running', { chat: 'c1' })] }) }, wait: 900 }),
  scene('project-looking', GO, { topics: { claude_session: () => one({ url: null, tail: 'Connecting…' }), jobs: () => ({ rows: [job('running')] }) }, wait: 900 }),
  scene('project-unlisted', GO, { topics: { claude: Object.assign(new Error(), { code: 'failed', msg: `tmux on mercy does not answer: ${LONG}` }) } }),
  scene('project-running', GO),
  scene('project-reused', GO, { topics: { claude: comes, jobs: { rows: [job('done', { state: 'running', reused: true, chat: 'c1', url: 'https://claude.ai/code/x' })] } }, wait: 1500, then: ({ page }) => press(page, /^Fix the count/) }),
  scene('project-no-link', GO, { topics: { claude: comes, claude_session: () => one({ url: null, tail: 'Connecting…' }), jobs: { rows: [job('done', { state: 'running', url: null })] } }, wait: 1500, then: ({ page }) => press(page, 'New session') }),
  scene('project-failed', GO, { topics: { claude: { rows: [row(0, 'GO_UDP', true)] }, claude_session: () => one({ dead: true, url: null }), jobs: { rows: [job('failed', { state: 'exited', chat: 'c1', tail: `Error: ${LONG}\nPane is dead (status 1)` })] } }, then: async ({ page }) => { await press(page, /^Fix the count/); } }),
  scene('session', `session:${KEYS[0]}`),
  scene('session-long', `session:${KEYS[0]}`, { pc: 'girni', topics: { claude_session: () => one({ label: LONG, folder: `/home/docketrun/${LONG}`, since: now() - 86_400 * 400, url: null, tail: Array.from({ length: 25 }, (_, i) => `${i} ${'x'.repeat(200)}`).join('\n') }) } }),
  scene('session-loading', `session:${KEYS[0]}`, { topics: { claude_session: undefined }, wait: 700 }),
  scene('session-ended', `session:${KEYS[0]}`, { topics: { claude_session: () => one({ dead: true, url: null, tail: 'Pane is dead (status 1)' }) } }),
  scene('session-stop', `session:${KEYS[0]}`, { then: ({ page }) => press(page, 'Stop') }),
  scene('session-stopping', `session:${KEYS[0]}`, { topics: { jobs: () => ({ rows: [job('running', {}, { id: 'j2', kind: 'claude.stop', title: 'Stop Claude in GO_UDP', line: 'It can take a minute.', rows: [{ key: KEYS[0] }] })] }) } }),
  scene('session-offline', `session:${KEYS[0]}`, { wait: 2200, then: async ({ page, pcs }) => { await page.waitForTimeout(500); pcs.mercy.online = false; pcs.mercy.drop(); } }),
  scene('claude', 'claude'),
  scene('claude-girni-nobody', 'claude', { pc: 'girni', acts: { 'claude.account': { claude: null, github: '' } } }),
  scene('claude-email', 'claude', { pc: 'girni', then: async ({ page }) => { await press(page, 'Another account'); await page.getByLabel('Email of the account').fill('no address'); await press(page, 'Next'); } }),
  scene('claude-page-comes', 'claude', { acts: { 'claude.login': () => new Promise(() => {}) }, wait: 1300, then: async ({ page }) => { await press(page, 'Another account'); await page.getByLabel('Email of the account').fill('x@y.de'); await press(page, 'Next'); await sayYes(page); } }),
  scene('claude-no-page', 'claude', { acts: { 'claude.login': fail('failed', 'Claude gave no sign-in page.', { screen: `Error: ${'no network '.repeat(30)}` }) }, then: async ({ page }) => { await press(page, 'Another account'); await page.getByLabel('Email of the account').fill('x@y.de'); await press(page, 'Next'); await sayYes(page); } }),
  // These two stand before the other steps: the check presses one of each look-alike button, and only here do "Paste" and "Log in" work.
  scene('claude-steps-clipboard', 'claude', { then: async (stage) => { await login(stage); await stage.page.context().grantPermissions(['clipboard-read', 'clipboard-write']); await stage.page.evaluate(() => navigator.clipboard.writeText('aCode-0123456789abcdef#state-0123456789')); } }),
  scene('claude-steps-typed', 'claude', { acts: code({}), then: async (stage) => { await login(stage); await stage.page.getByLabel('Enter the code').fill('aCode-0123456789abcdef#state-0123456789'); } }),
  scene('claude-steps', 'claude', { then: (stage) => login(stage, `${LONG}@${LONG}.example.com`) }),
  scene('claude-steps-wrong', 'claude', { then: async (stage) => { await login(stage); await stage.page.getByLabel('Enter the code').fill('GO_UDP'); await press(stage.page, 'Log in'); } }),
  scene('claude-steps-reload', 'claude', { set: { init: () => sessionStorage.setItem('vpc-claude-login:mercy', '{"step":"code","email":"x@y.de"}') } }),
  scene('claude-steps-renews', 'claude', { set: { init: () => sessionStorage.setItem('vpc-claude-login:mercy', '{"step":"code","email":"x@y.de"}') }, acts: { 'claude.login': () => new Promise(() => {}) }, then: async ({ page }) => { await press(page, 'Get a new page'); await sayYes(page); }, wait: 600 }),
  scene('claude-ok', 'claude', { acts: code({ running: 3 }), then: (stage) => send(stage) }),
  scene('claude-failed', 'claude', { acts: code({ result: 'failed', screen: 'OAuth error: invalid code' }), then: (stage) => send(stage) }),
  scene('claude-pending', 'claude', { acts: code({ result: 'pending' }), then: (stage) => send(stage) }),
  scene('claude-gone', 'claude', { pc: 'girni', acts: code({ result: 'gone' }), then: (stage) => send(stage) }),
  scene('github-gone', 'github', { pc: 'girni', acts: { 'github.result': { state: 'gone', user: null, screen: '' } }, then: github }),
  scene('claude-checking', 'claude', { acts: { 'claude.login_code': () => new Promise(() => {}) }, then: (stage) => send(stage), wait: 900 }),
  scene('list-locked-offline', undefined, { unlocked: false, wait: 2600, then: async ({ page, pcs }) => { await button(page, 'Close').click().catch(() => {}); pcs.mercy.online = false; pcs.mercy.drop(); } }),
  scene('project-unread', GO, { topics: { claude_session: Object.assign(new Error(), { code: 'failed', msg: `The screen of the chat could not be read: ${LONG}` }) } }),
  scene('github', 'github', { acts: { 'claude.account': { claude: null, github: null } } }),
  scene('github-code', 'github', { pc: 'girni', then: github }),
  scene('github-late', 'github', { then: async (stage) => { await github(stage); await stage.page.evaluate(() => { const late = Date.now() + 16 * 60_000; Date.now = () => late; }); }, wait: 1300 }),
  scene('github-failed', 'github', { acts: { 'github.result': { state: 'failed', user: null, screen: `failed to authenticate via web browser: ${LONG}` } }, then: github }),
  scene('github-ok', 'github', { acts: { 'github.result': { state: 'ok', user: LONG, screen: '' } }, then: github }),
  scene('project-unread-chats', GO, { topics: free, acts: { 'claude.project': fail('failed', 'mercy could not read the past chats.') } }),
  scene('project-twin', GO, { acts: { ...twins, 'claude.project': fail('failed', 'mercy could not say which folder this is.') } }),
  scene('project-twin-loading', GO, { acts: { ...twins, 'claude.project': () => new Promise(() => {}) }, wait: 700 }),
  scene('claude-error', 'claude', { acts: { 'claude.account': fail('timeout', 'Claude on mercy did not answer within 20 s.') } }),
  scene('claude-loading', 'claude', { acts: { 'claude.account': () => new Promise(() => {}) }, wait: 700 }),
  // The tile of the overview, with the number of sessions that run.
  scene('quick', undefined, { set: { path: ['mercy', 'overview'] }, topics: { slow: { claude_sessions: 2, disks: [], temps: [], fans: [], smart: [], course: [] } } }),
];
