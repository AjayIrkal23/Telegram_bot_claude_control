// The seven pages under System, in every state that can be. A scene of src/areas/system/scenes.mjs stands where one shows the state
// already; the others are the filled page with something changed. The names of the PCs are those of the stage.
import { finger } from './login.mjs';

export const impossible = {
  'power:empty': 'the page always has its restart and switch-off buttons and the desktop part',
  'logs:shared': 'the journal page says and offers the same on a PC that others use; its sheet of one line is pressed once',
};

/** Nothing in them, per page. */
const EMPTY = {
  processes: { procs: { total: 0, rows: [] } }, services: { services: { rows: [], failed: 0 } }, containers: { containers: { rows: [] } },
  logs: { journal: { rows: [], skipped: 0, cursor: null } }, users: { users: { rows: [] } },
  updates: { updates: { apt: [], snap: [], firmware: [], reboot_required: [], auto: false, listed_at: 0 } },
};
/** The topic that each page is about: not yet there, or refused. */
const TOPIC = { power: 'sessions', processes: 'procs', services: 'services', containers: 'containers', logs: 'journal', updates: 'updates', users: 'users' };
/** The pages that stand in `filled`; `power` and so on. */
const PAGES = Object.keys(TOPIC);

/** A press may lead to a page or a sheet that asks for more than the scene gives. */
export const answers = { 'power.impact': { running: [], users: [] } };

const offline = async (page, { pcs }) => {
  await page.waitForTimeout(500);
  for (const fake of Object.values(pcs)) { fake.online = false; fake.drop(); }
  await page.getByText('Reconnecting…').waitFor();          // it moves the whole page down, 1.5 s later
};
/** A topic that fails: before its first value (the page has nothing), or after it (the old values stay). On a computer the list of the settings asks for some of them too. */
const fails = (topic) => async (page, { pcs }) => {
  await page.waitForTimeout(600);
  for (const { id } of pcs.mercy.heard.filter((message) => message.t === 'sub' && message.topic === topic)) {
    pcs.mercy.send({ t: 'res', id, ok: false, code: 'failed', msg: 'Something went wrong on mercy. The log of vpc-agent says what.' });
  }
};

const press = (page, name) => page.getByRole('button', { name, exact: typeof name === 'string' }).first().click();          // "Check now" is another one
const fill = (page, label, text) => page.getByLabel(label).fill(text);
/** A program sheet with a name typed; an apt name is checked first, so that the button that changes something stands there. */
const program = (row, name, kind) => async (page) => {
  await press(page, row);
  if (kind === 'snap') await page.getByRole('tab', { name: 'Snap' }).click();
  await fill(page, 'Name of the program', name);
  if (kind === 'snap') return;
  await press(page, 'Check');
  await page.getByText('Removed (2)').waitFor();
};

/**
 * What asks first is sent only by a press inside its question, and a question of root is answered by a hold only with the fingerprint
 * on, since no press types a PIN. Each of these opens one sheet of a filled page and is pressed whole (`again`): its buttons look like
 * those of an earlier scene, but a question stands behind them.
 */
export function asking(set, then = async () => {}, byFinger = true) {
  const [pc] = set.path;
  const locked = byFinger ? { unlocked: false } : {};
  return Object.assign(async (page, world) => {
    if (byFinger) await finger(page);
    await then(page, world);
    await page.waitForTimeout(300);
  }, { set: { ...set, door: 'tg', size: 'phone', pcs: { ...set.pcs, [pc]: { ...set.pcs[pc], ...locked } } }, wait: 700, again: true });
}

function asks(from) {
  const sheet = (name, byFinger) => asking(from(name).set, from(name), byFinger);
  const on = (name, pc, path) => ({ ...from(name).set, path: [pc, 'settings', ...path] });
  const row = (name, pattern, byFinger) => asking(from(name).set, (page) => press(page, pattern), byFinger);
  const updates = from('updates').set.pcs.girni.topics;
  const firmware = { ...updates.updates, apt: [], snap: [], reboot_required: [], auto: false };
  // The list without a running job: while one runs, installing and removing are grey.
  const idle = from('program-sheet').set;
  return {
    'power:ask': asking(on('power', 'girni', ['power'])),
    // "Screens off" asks on a shared PC only; on the page it is one of a row of five, of which three are pressed.
    'power:ask-quick': asking({ ...from('power-quick').set, path: ['girni', 'overview'] }, undefined, false),
    'processes:ask-protected': sheet('process-sheet'),
    'processes:ask-own': row('processes', /worker-3-with/, false),
    'processes:ask-any': row('processes', /worker-4-with/, false),
    'services:ask-user': asking(from('services').set, async (page) => {
      await press(page, /^Filter/);
      await page.getByRole('tab', { name: 'User' }).click();
      await press(page, 'Close');
      await press(page, /docketrun-license/);
    }, false),
    'services:ask-protected': sheet('service-sheet'),
    'services:ask-pm2': sheet('pm2-sheet'),
    'containers:ask-protected': sheet('container-sheet'),
    'updates:ask-upgrade': sheet('upgrade-sheet'),
    'updates:ask-remove': sheet('program-sheet'),
    'updates:ask-install': asking(idle, program(/Install a program/, 'htop')),
    'updates:ask-snap-install': asking(idle, program(/Install a program/, 'code', 'snap')),
    'updates:ask-snap-remove': asking(idle, program(/Remove a program/, 'code', 'snap')),
    // Alone on the page: else every row of the long list is pressed once more.
    'updates:ask-firmware': asking({ ...from('updates').set, pcs: { girni: { ...from('updates').set.pcs.girni, topics: { ...updates, updates: firmware, jobs: { rows: [] } } } } }),
    'users:ask-add': asking(from('user-add').set, async (page, world) => {
      await from('user-add')(page, world);
      await fill(page, 'Short name', 'anna');
      await fill(page, 'Full name', 'Anna');
      await fill(page, 'Password', 'a long pass word');
    }),
    'users:ask-account': asking(from('user-sheet').set, async (page, world) => {
      await from('user-sheet')(page, world);
      await fill(page, 'New password', 'a long pass word');
    }),
    'users:ask-autologin': sheet('users'),
    // The list of the settings says beside "Updates" how many there are.
    'updates:in-settings': Object.assign(async () => {}, { set: { ...from('updates').set, path: ['girni', 'settings'] }, wait: 700 }),
  };
}

export function states(from) {
  const found = asks(from);
  for (const page of PAGES) {
    const full = from(page);
    const base = full.set.pcs.mercy;
    const open = (pc, options = {}, then = async () => {}, wait = 700) => Object.assign((...args) => then(...args), {
      set: { door: 'tg', path: [pc, 'settings', page], pcs: { [pc]: { ...full.set.pcs[pc], ...options } } }, wait,
    });
    const without = { ...base.topics, [TOPIC[page]]: undefined };
    Object.assign(found, {
      [`${page}:filled`]: full,
      [`${page}:loading`]: page === 'processes' ? from('processes-loading') : page === 'services' ? from('services-loading') : open('mercy', { topics: without }),
      [`${page}:error`]: open('mercy', { topics: without }, fails(TOPIC[page])),
      [`${page}:offline`]: page === 'processes' ? from('processes-offline') : open('mercy', {}, offline),
      [`${page}:locked`]: page === 'services' ? from('services-locked') : open('mercy', { unlocked: false }),
      [`${page}:shared`]: open('girni'),
      // Nobody sits at it: who is logged in came over SSH.
      [`${page}:no-desktop`]: open('mercy', { caps: { desktop: false }, topics: { ...base.topics, sessions: { rows: base.topics.sessions.rows.filter(({ remote }) => remote) } } }),
    });
    if (EMPTY[page]) found[`${page}:empty`] = open('mercy', { topics: { ...base.topics, ...EMPTY[page] } });
    // A topic that the PC reads once: old values, why they are old and "Try again" above them.
    if (page === 'users') found['users:old'] = open('mercy', {}, fails(TOPIC.users));
  }
  return found;
}
