// The pages under System, their sheets and states, with the longest texts that can come (ui-shell.md 2.1).
import { hold } from '../../../scripts/scenes.mjs';
import { containers, jobs, journal, logs, pm2, procs, services, sessions, simulation, timers, updates, users, why } from './scene-data.mjs';

const settings = (args) => (args.panel === 'users'
  ? [{ id: 'autologin', label: 'Automatic login', kind: 'toggle', value: true, hint: 'While it is off, there is no desktop after a restart', act: { id: 'sys.autologin', arg: 'on' } }]
  : [{ id: 'power.mode', label: 'Power mode', kind: 'choice', value: 'performance', options: [{ v: 'performance', label: 'Performance' }], act: { id: 'power.profile', arg: 'name' } },
    { id: 'blank', label: 'Screen blank after', kind: 'choice', value: 900, options: [{ v: 900, label: '15 minutes' }] }]);
const acts = { 'settings.list': settings, 'pkg.simulate': simulation };
const topics = { procs, services, timers, pm2, containers, updates, users, sessions, journal, container_logs: logs, jobs: { rows: [] } };
const pcs = (over = {}) => ({ mercy: { topics, acts, ...over.mercy }, girni: { topics, acts, ...over.girni } });
const at = (pc, id, rest = [], over) => ({ door: 'tg', path: [pc, 'settings', id, ...rest], pcs: pcs(over) });
const button = (page, name) => page.getByRole('button', { name, exact: typeof name === 'string' }).first();
const tap = (name) => async ({ page }) => { await button(page, name).click(); await page.waitForTimeout(300); };
const nothing = { topics: { ...topics, procs: { total: 0, rows: [] }, services: { rows: [], failed: 0 }, containers: { rows: [] }, users: { rows: [] }, journal: { rows: [], skipped: 0, cursor: null }, updates: { apt: [], snap: [], firmware: [], reboot_required: [], auto: false, listed_at: 0 } } };

export const scenes = [
  { name: 'power', set: at('mercy', 'power') },
  {
    name: 'power-girni-planned', set: at('girni', 'power'),
    do: async ({ page, pcs: fakes }) => {
      await page.waitForTimeout(400);
      fakes.girni.change({ id: 'c1', kind: 'count', what: 'Restart', net: false, seconds_left: 3000, state: 'pending', undo_act: 'power.cancel' });
    },
  },
  { name: 'power-restart', set: at('girni', 'power', [], { girni: { acts: { ...acts, 'power.impact': { running: [{ name: 'pm2-docketrun', why: 'Counting and uploads stop.' }, { name: 'DOCKET-Flask_Application-5001', why: why }], users: [{ user: 'docketrun', idle_s: 180 }] } } } }), do: async ({ page }) => { await tap('Restart')({ page }); await button(page, 'Hold to confirm').waitFor(); } },
  { name: 'processes', set: at('girni', 'processes') },
  { name: 'processes-empty', set: at('mercy', 'processes', [], { mercy: nothing }) },
  { name: 'processes-loading', set: { door: 'tg', path: ['mercy', 'settings', 'processes'], pcs: { mercy: { topics: { procs: undefined } } } } },
  {
    name: 'processes-offline', set: at('mercy', 'processes'), wait: 1800,
    do: async ({ page, pcs: fakes }) => { await page.waitForTimeout(600); fakes.mercy.online = false; fakes.mercy.drop(); },
  },
  { name: 'process-sheet', set: at('girni', 'processes'), do: async ({ page }) => { await page.getByRole('button', { name: /DOCKET-Flask/ }).first().click(); await page.waitForTimeout(400); } },
  { name: 'services', set: at('girni', 'services') },
  { name: 'services-filter', set: at('mercy', 'services'), do: tap(/^Filter/) },
  { name: 'service-sheet', set: at('mercy', 'services'), do: async ({ page }) => { await page.getByRole('button', { name: /NetworkManager/ }).first().click(); await page.waitForTimeout(300); } },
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
  { name: 'upgrade-sheet', set: at('girni', 'updates'), do: async ({ page }) => { await button(page, 'Upgrade all').click(); await page.getByText('Removed (2)').waitFor(); } },
  {
    name: 'program-sheet', set: at('mercy', 'updates'),
    do: async ({ page }) => {
      await page.getByRole('button', { name: /Remove a program/ }).click();
      await page.getByLabel('Name of the program').fill('network-manager');
      await button(page, 'Check').click();
      await page.getByText('Removed (2)').waitFor();
    },
  },
  { name: 'users', set: at('mercy', 'users') },
  { name: 'user-add', set: at('mercy', 'users'), do: tap('Add') },
  { name: 'user-sheet', set: at('girni', 'users'), do: async ({ page }) => { await page.getByRole('button', { name: /a-very-long-account-name/ }).first().click(); await page.waitForTimeout(300); } },
  { name: 'services-locked', set: { path: ['mercy', 'settings', 'services'], pcs: { mercy: { unlocked: false, topics } } }, wait: 700 },
];
export { hold };
