// The pages under System, their sheets and states, with the longest texts that can come (ui-shell.md 2.1).
import { held, hold } from '../../../scripts/scenes.mjs';
import { containers, jobs, journal, logs, pm2, procs, refused, servicesOf, sessions, simulate, timers, updates, users, why } from './scene-data.mjs';

const settings = (args) => (args.panel === 'users'
  ? [{ id: 'autologin', label: 'Automatic login', kind: 'toggle', value: true, hint: 'While it is off, there is no desktop after a restart', act: { id: 'sys.autologin', arg: 'on' } }]
  : [{ id: 'power.mode', label: 'Power mode', kind: 'choice', value: 'performance', options: [{ v: 'performance', label: 'Performance' }], act: { id: 'power.profile', arg: 'name' } },
    { id: 'blank', label: 'Screen blank after', kind: 'choice', value: 900, options: [{ v: 900, label: '15 minutes' }] }]);
const acts = { 'settings.list': settings, 'pkg.simulate': simulate };
const refusedSnap = { id: 'j2', title: 'Install code', kind: 'pkg.snap.install', state: 'failed', progress: null, line: 'error: This revision of snap "code" was published using classic confinement.', started: 1_790_000_000, root: true };
const topics = { procs, services: servicesOf('mercy'), timers, pm2, containers, updates, users, sessions, journal, container_logs: logs, jobs: { rows: [] } };
const pcs = (over = {}) => ({ mercy: { topics, acts, ...over.mercy }, girni: { topics: { ...topics, services: servicesOf('girni') }, acts, ...over.girni } });
const at = (pc, id, rest = [], over) => ({ door: 'tg', path: [pc, 'settings', id, ...rest], pcs: pcs(over) });
const button = (page, name) => page.getByRole('button', { name, exact: typeof name === 'string' }).first();
const tap = (name) => async ({ page }) => { await button(page, name).click(); await page.waitForTimeout(300); };
const nothing = { topics: { ...topics, procs: { total: 0, rows: [] }, services: { rows: [], failed: 0 }, containers: { rows: [] }, users: { rows: [] }, journal: { rows: [], skipped: 0, cursor: null }, updates: { apt: [], snap: [], firmware: [], reboot_required: [], auto: false, listed_at: 0 } } };
// What the PC sends when a reading fails later: the values stay and are old. Which number the topic has is not known here.
const trouble = async ({ page, pcs: fakes }) => {
  await page.waitForTimeout(600);
  for (let id = 1; id <= 60; id += 1) fakes.mercy.send({ t: 'res', id, ok: false, code: 'failed', msg: 'The reading stopped: the program that lists these ended.' });
  await page.getByRole('alert').first().waitFor();
};
const removes = (name) => async ({ page }) => {
  await page.getByRole('button', { name: /Remove a program/ }).click();
  await page.getByLabel('Name of the program').fill(name);
  await button(page, 'Check').click();
  await page.getByText('Removed (2)').waitFor();
};

export const scenes = [
  { name: 'power', set: at('mercy', 'power') },
  {
    name: 'power-girni-planned', set: at('girni', 'power'),
    do: async ({ page, pcs: fakes }) => {
      await page.waitForTimeout(400);
      fakes.girni.change({ id: 'c1', kind: 'count', what: 'Restart', net: false, seconds_left: 3000, state: 'pending', undo_act: 'power.cancel' });
    },
  },
  { name: 'power-restart', set: at('girni', 'power', [], { girni: { acts: { ...acts, 'power.impact': { running: [{ name: 'pm2-docketrun', why: 'Counting and uploads stop.' }, { name: 'DOCKET-Flask_Application-5001', why: why }], users: [{ user: 'docketrun', idle_s: 180 }] } } } }), do: async ({ page }) => { await tap('Restart girni')({ page }); await held(page).waitFor(); } },
  { name: 'processes', set: at('girni', 'processes') },
  { name: 'processes-tree', set: at('girni', 'processes'), do: tap('Tree') },
  { name: 'processes-empty', set: at('mercy', 'processes', [], { mercy: nothing }) },
  { name: 'processes-loading', set: { door: 'tg', path: ['mercy', 'settings', 'processes'], pcs: { mercy: { topics: { procs: undefined } } } } },
  {
    name: 'processes-offline', set: at('mercy', 'processes'), wait: 1800,
    do: async ({ page, pcs: fakes }) => { await page.waitForTimeout(600); fakes.mercy.online = false; fakes.mercy.drop(); },
  },
  { name: 'process-sheet', set: at('girni', 'processes'), do: async ({ page }) => { await page.getByRole('button', { name: /DOCKET-Flask/ }).first().click(); await page.waitForTimeout(400); } },
  // One program that a service started and one that lives in a container: each has its own way to stop it.
  { name: 'process-sheet-service', set: at('girni', 'processes'), do: tap(/worker-1-with/) },
  { name: 'process-sheet-container', set: at('girni', 'processes'), do: tap(/worker-2-with/) },
  { name: 'services', set: at('girni', 'services') },
  { name: 'services-filter', set: at('mercy', 'services'), do: tap(/^Filter/) },
  { name: 'service-sheet', set: at('mercy', 'services'), do: async ({ page }) => { await page.getByRole('button', { name: /NetworkManager/ }).first().click(); await page.waitForTimeout(300); } },
  // The PC locks itself under an open sheet, and he shuts the unlock sheet that comes by itself.
  { name: 'service-sheet-locks', set: at('girni', 'services'), do: async ({ page, pcs: fakes }) => { await tap(/NetworkManager/)({ page }); fakes.girni.lock(); await page.getByRole('dialog', { name: 'Unlock girni' }).getByRole('button', { name: 'Close' }).click(); await page.waitForTimeout(400); } },
  { name: 'timers', set: at('mercy', 'services'), do: async ({ page }) => { await page.getByRole('tab', { name: 'Timers' }).click(); await page.waitForTimeout(300); } },
  { name: 'timer-sheet', set: at('mercy', 'services'), do: async ({ page }) => { await page.getByRole('tab', { name: 'Timers' }).click(); await page.getByRole('button', { name: /sysstat/ }).first().click(); await page.waitForTimeout(300); } },
  { name: 'pm2', set: at('girni', 'services', [], { girni: { caps: { pm2: true } } }), do: async ({ page }) => { await page.getByRole('tab', { name: 'pm2' }).click(); await page.waitForTimeout(300); } },
  { name: 'pm2-sheet', set: at('girni', 'services', [], { girni: { caps: { pm2: true } } }), do: async ({ page }) => { await page.getByRole('tab', { name: 'pm2' }).click(); await page.getByRole('button', { name: /ppl-backend/ }).first().click(); await page.waitForTimeout(300); } },
  { name: 'containers', set: at('girni', 'containers') },
  { name: 'containers-empty', set: at('mercy', 'containers', [], { mercy: nothing }) },
  { name: 'container-sheet', set: at('girni', 'containers'), do: async ({ page }) => { await page.getByRole('button', { name: /cvat_server/ }).first().click(); await page.waitForTimeout(300); } },
  { name: 'container-logs', set: at('girni', 'containers', ['a'.repeat(64)]) },
  { name: 'logs', set: at('mercy', 'logs') },
  { name: 'logs-unit', set: at('mercy', 'logs', ['a-service-with-a-very-long-name-indeed-and-more@dev-disk-by\\x2duuid-4a1f.service']) },
  { name: 'logs-filters', set: at('mercy', 'logs'), do: tap(/^Filters/) },
  { name: 'logs-line', set: at('mercy', 'logs'), do: async ({ page }) => { await page.getByRole('button', { name: /very long line/ }).first().click(); await page.waitForTimeout(300); } },
  { name: 'logs-empty', set: at('mercy', 'logs', [], { mercy: nothing }) },
  { name: 'updates', set: at('girni', 'updates', [], { girni: { topics: { ...topics, jobs } } }) },
  { name: 'updates-none', set: at('mercy', 'updates', [], { mercy: nothing }) },
  { name: 'updates-list-only', set: at('girni', 'updates', [], { girni: { switches: { updates: 'list_only' } } }) },
  { name: 'updates-classic', set: at('mercy', 'updates', [], { mercy: { topics: { ...topics, jobs: { rows: [refusedSnap] } } } }) },
  { name: 'upgrade-sheet-failed', set: at('girni', 'updates', [], { girni: { acts: { ...acts, 'pkg.simulate': () => { throw { code: 'failed', msg: 'apt could not say what would be upgraded.' }; } } } }), do: async ({ page }) => { await button(page, 'Upgrade all').click(); await button(page, 'Try again').waitFor(); } },
  // The quick switches of this area stand on the overview.
  { name: 'power-quick', set: { door: 'tg', path: ['mercy', 'overview'], pcs: pcs() }, wait: 900 },
  { name: 'power-wake', set: at('mercy', 'power', [], { girni: { online: false } }), wait: 900 },
  { name: 'upgrade-sheet', set: at('girni', 'updates'), do: async ({ page }) => { await button(page, 'Upgrade all').click(); await page.getByText('Removed (2)').waitFor(); } },
  { name: 'program-sheet', set: at('mercy', 'updates'), do: removes('evolution') },
  { name: 'program-sheet-refused', set: at('mercy', 'updates'), do: removes('network-manager') },
  { name: 'users', set: at('mercy', 'users') },
  { name: 'user-add', set: at('mercy', 'users'), do: tap('Add') },
  { name: 'user-sheet', set: at('girni', 'users'), do: async ({ page }) => { await page.getByRole('button', { name: /a-very-long-account-name/ }).first().click(); await page.waitForTimeout(300); } },
  { name: 'services-locked', set: { door: 'tg', path: ['mercy', 'settings', 'services'], pcs: { mercy: { unlocked: false, topics } } }, wait: 700 },
  // A reading that fails after the first one, empty answers, and the longest names in the titles of sheets.
  { name: 'processes-trouble', set: at('mercy', 'processes'), do: trouble },
  { name: 'timers-trouble', set: at('mercy', 'services'), do: async (shown) => { await shown.page.getByRole('tab', { name: 'Timers' }).click(); await trouble(shown); } },
  { name: 'logs-trouble', set: at('mercy', 'logs'), do: trouble },
  { name: 'containers-trouble', set: at('mercy', 'containers'), do: trouble },
  { name: 'processes-no-match', set: at('mercy', 'processes', ['nothing-is-called-like-this-at-all'], { mercy: nothing }) },
  { name: 'services-none-fit', set: at('mercy', 'services', [], { mercy: nothing }), do: async ({ page }) => { await page.getByRole('searchbox').fill('zzzz'); await button(page, 'Show all').waitFor(); } },
  { name: 'logs-nothing-fits', set: at('mercy', 'logs', ['a-service-with-a-very-long-name-indeed-and-more.service'], { mercy: nothing }) },
  { name: 'logs-boot-before', set: at('mercy', 'logs'), do: async ({ page }) => { await tap(/^Filters/)({ page }); await page.getByRole('tab', { name: 'The one before' }).click(); await page.getByRole('button', { name: 'Close' }).click(); await page.waitForTimeout(500); } },
  { name: 'logs-unit-before', set: at('mercy', 'logs', ['NetworkManager.service']), do: async ({ page }) => { await tap(/^Filters/)({ page }); await page.getByRole('tab', { name: 'The one before' }).click(); await page.getByRole('button', { name: 'Close' }).click(); await page.getByRole('searchbox', { name: /^Text in/ }).fill('timeout'); await page.waitForTimeout(900); } },
  { name: 'logs-filters-old', set: at('mercy', 'logs'), do: async (shown) => { await tap(/^Filters/)(shown); await trouble(shown); } },
  { name: 'services-loading', set: { door: 'tg', path: ['mercy', 'settings', 'services'], pcs: { mercy: { topics: { services: undefined } } } } },
  { name: 'process-sheet-refused', set: at('girni', 'processes', [], { girni: { topics: { ...topics, procs: { total: 1, rows: [refused] } } } }), do: tap(/NetworkManager/) },
  { name: 'container-logs-empty', set: at('girni', 'containers', ['a'.repeat(64)], { girni: { topics: { ...topics, container_logs: { rows: [], skipped: 0 } } } }) },
  { name: 'process-sheet-locked', set: at('mercy', 'processes', [], { mercy: { unlocked: false, topics: { ...topics, procs: { total: 1, rows: [{ ...procs.rows[3], cmd: undefined }] } } } }), do: async ({ page }) => { await page.getByRole('button', { name: /worker-3/ }).first().click(); await page.waitForTimeout(400); } },
  { name: 'service-sheet-long', set: at('mercy', 'services'), do: tap(/docketrun-license/) },
  { name: 'timer-sheet-long', set: at('mercy', 'services'), do: async ({ page }) => { await page.getByRole('tab', { name: 'Timers' }).click(); await tap(/a-timer-with/)({ page }); } },
  { name: 'pm2-sheet-long', set: at('girni', 'services', [], { girni: { caps: { pm2: true } } }), do: async ({ page }) => { await page.getByRole('tab', { name: 'pm2' }).click(); await tap(/cpvconverter/)({ page }); } },
  { name: 'container-sheet-off', set: at('girni', 'containers'), do: tap(/udpclone_postgres/) },
];
export { hold };
