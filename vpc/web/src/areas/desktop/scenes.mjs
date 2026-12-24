// Every page of the desktop and its states, with the longest texts that can come (ui-shell.md 2.1).
import { apps, clip, displays, guard, panels, permissions, windows } from './scene-data.mjs';

const settings = (args) => panels[args.panel] ?? [];
const acts = { 'settings.list': settings, 'apps.icons': {}, 'apps.permissions': permissions, 'clip.get': { text: clip } };
const topics = { displays, apps, windows, guard };
const caps = { face_guard: true, extension: true, mutter: true };
const pcs = (over = {}) => ({ mercy: { topics, acts, caps, ...over.mercy }, girni: { topics, acts, caps: { mutter: false, x11: true }, ...over.girni } });
const at = (id, over, pc = 'mercy') => ({ door: 'tg', path: [pc, 'settings', id], pcs: pcs(over) });
const button = (page, name) => page.getByRole('button', { name, exact: typeof name === 'string' }).first();
const tap = (name) => async ({ page }) => { await button(page, name).click(); await page.waitForTimeout(350); };
const PAGES = ['displays', 'mouse', 'keyboard', 'datetime', 'region', 'about', 'appearance', 'dock', 'multitasking', 'notifications',
  'search', 'apps', 'windows', 'clipboard', 'accessibility', 'privacy', 'sharing', 'color', 'accounts', 'guard'];
const empty = { topics: { ...topics, apps: { rows: [] }, windows: { rows: [] }, displays: { serial: null, monitors: [], layout_mode: 1 } }, acts: { ...acts, 'settings.list': () => [] } };
const never = () => new Promise(() => {});
const broken = () => { throw Object.assign(new Error('gsettings.py did not answer.'), { code: 'failed', msg: 'gsettings.py did not answer.' }); };

export const scenes = [
  ...PAGES.map((id) => ({ name: id, set: at(id) })),
  ...['displays', 'mouse', 'apps', 'windows'].map((id) => ({ name: `${id}-loading`, set: at(id, { mercy: { topics: { guard }, acts: { ...acts, 'settings.list': never } } }), wait: 700 })),
  ...['displays', 'apps', 'windows'].map((id) => ({ name: `${id}-empty`, set: at(id, { mercy: empty }) })),
  { name: 'mouse-error', set: at('mouse', { mercy: { acts: { ...acts, 'settings.list': broken } } }) },
  { name: 'keyboard-error', set: at('keyboard', { mercy: { acts: { ...acts, 'settings.list': broken } } }) },
  {
    name: 'appearance-offline', set: at('appearance'), wait: 1800,
    do: async ({ page, pcs: fakes }) => { await page.waitForTimeout(600); fakes.mercy.online = false; fakes.mercy.drop(); },
  },
  { name: 'displays-locked', set: { path: ['mercy', 'settings', 'displays'], pcs: pcs({ mercy: { unlocked: false } }) }, wait: 700 },
  { name: 'windows-later', set: at('windows', { mercy: { topics: { ...topics, windows: { rows: [], reason: 'This comes after the next log-out at mercy.' } } } }) },
  { name: 'clipboard-later', set: at('clipboard', { mercy: { caps: { mutter: true, extension: false } } }) },
  { name: 'clipboard-got', set: at('clipboard'), do: tap('Get from PC') },
  { name: 'guard-absent', set: at('guard', {}, 'girni') },
  { name: 'monitor-sheet', set: at('displays'), do: async ({ page }) => { await page.getByRole('button', { name: /^Samsung/ }).last().click(); await page.waitForTimeout(350); } },
  { name: 'app-sheet', set: at('apps'), do: async ({ page }) => { await page.getByRole('button', { name: /A very long name/ }).first().click(); await page.waitForTimeout(350); } },
  { name: 'window-sheet', set: at('windows'), do: async ({ page }) => { await page.getByRole('button', { name: /very long title/ }).first().click(); await page.waitForTimeout(350); } },
  { name: 'shortcut-sheet', set: at('keyboard'), do: async ({ page }) => { await page.getByRole('button', { name: /one workspace to the left/ }).first().click(); await page.waitForTimeout(350); } },
  { name: 'custom-add', set: at('keyboard'), do: tap('Add') },
  { name: 'app-notifications', set: at('notifications'), do: async ({ page }) => { await page.getByRole('button', { name: /^Files/ }).first().click(); await page.waitForTimeout(350); } },
];
