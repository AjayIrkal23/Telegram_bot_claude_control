// Every page of the desktop and its states, with the longest texts that can come (ui-shell.md 2.1).
import { apps, clip, displays, guard, mirrored, permissions, pixels, rowsOf, stacked, unlike, windows } from './scene-data.mjs';

const ICON = `data:image/svg+xml;base64,${btoa('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="7" fill="#3584e4"/><circle cx="16" cy="16" r="7" fill="#fff"/></svg>')}`;

const settings = (args) => rowsOf(args.panel, 'mercy');
const acts = { 'settings.list': settings, 'apps.icons': {}, 'apps.permissions': permissions, 'clip.get': { text: clip } };
const topics = { displays, apps, windows, guard };
const caps = { face_guard: true, extension: true, mutter: true };
const own = { ...acts, 'settings.list': (args) => rowsOf(args.panel, 'girni') };
const pcs = (over = {}) => ({ mercy: { topics, acts, caps, ...over.mercy }, girni: { topics, acts: own, caps: { mutter: false, x11: true }, ...over.girni } });
const at = (id, over, pc = 'mercy') => ({ door: 'tg', path: [pc, 'settings', id], pcs: pcs(over) });
const button = (page, name) => page.getByRole('button', { name, exact: typeof name === 'string' }).first();
const tap = (name) => async ({ page }) => { await button(page, name).click(); await page.waitForTimeout(350); };
const PAGES = ['displays', 'mouse', 'keyboard', 'datetime', 'region', 'about', 'appearance', 'dock', 'multitasking', 'notifications',
  'search', 'apps', 'windows', 'clipboard', 'accessibility', 'privacy', 'sharing', 'color', 'accounts', 'guard'];
const empty = { topics: { ...topics, apps: { rows: [] }, windows: { rows: [] }, displays: { serial: null, monitors: [], layout_mode: 1 } }, acts: { ...acts, 'settings.list': () => [] } };
const never = () => new Promise(() => {});
const SILENT = 'The settings of mercy did not answer.';
const broken = () => { throw Object.assign(new Error(SILENT), { code: 'failed', msg: SILENT }); };

export const scenes = [
  ...PAGES.map((id) => ({ name: id, set: at(id) })),
  // `undefined` takes back what the stage gives a PC by itself (`core/testing/fixtures.ts`): only so is nothing there yet.
  ...['displays', 'mouse', 'apps', 'windows'].map((id) => ({ name: `${id}-loading`, set: at(id, { mercy: { topics: { guard, displays: undefined, apps: undefined }, acts: { ...acts, 'settings.list': never } } }), wait: 700 })),
  ...['displays', 'apps', 'windows'].map((id) => ({ name: `${id}-empty`, set: at(id, { mercy: empty }) })),
  { name: 'mouse-error', set: at('mouse', { mercy: { acts: { ...acts, 'settings.list': broken } } }) },
  { name: 'keyboard-error', set: at('keyboard', { mercy: { acts: { ...acts, 'settings.list': broken } } }) },
  {
    name: 'appearance-offline', set: at('appearance'), wait: 1800,
    do: async ({ page, pcs: fakes }) => { await page.waitForTimeout(600); fakes.mercy.online = false; fakes.mercy.drop(); },
  },
  ...['displays', 'keyboard', 'apps'].map((id) => ({ name: `${id}-locked`, set: { path: ['mercy', 'settings', id], pcs: pcs({ mercy: { unlocked: false } }) }, wait: 700 })),
  { name: 'windows-later', set: at('windows', { mercy: { topics: { ...topics, windows: { rows: [], reason: 'This comes after the next log-out at mercy.' } } } }) },
  { name: 'clipboard-later', set: at('clipboard', { mercy: { caps: { mutter: true, extension: false } } }) },
  { name: 'clipboard-got', set: at('clipboard'), do: tap('Get from PC') },
  { name: 'guard-absent', set: at('guard', {}, 'girni') },
  { name: 'monitor-sheet', set: at('displays'), do: async ({ page }) => { await page.getByRole('button', { name: /^Samsung/ }).last().click(); await page.waitForTimeout(350); } },
  { name: 'app-sheet', set: at('apps'), do: async ({ page }) => { await page.getByRole('button', { name: /A very long name/ }).first().click(); await page.waitForTimeout(350); } },
  { name: 'window-sheet', set: at('windows'), do: async ({ page }) => { await page.getByRole('button', { name: /very long title/ }).first().click(); await page.waitForTimeout(350); } },
  { name: 'shortcut-sheet', set: at('keyboard'), do: async ({ page }) => { await page.getByRole('button', { name: /one workspace to the left/ }).first().click(); await page.waitForTimeout(350); } },
  { name: 'custom-add', set: at('keyboard'), do: tap('Add') },
  // With its state: at a desk width the bar at the top has a button "Files" of its own.
  { name: 'app-notifications', set: at('notifications'), do: async ({ page }) => { await page.getByRole('button', { name: /^Files\s*On$/ }).click(); await page.waitForTimeout(350); } },
  { name: 'displays-stacked', set: at('displays', { mercy: { topics: { ...topics, displays: stacked } } }) },
  {
    name: 'monitor-sheet-unlike', set: at('displays', { mercy: { topics: { ...topics, displays: unlike } } }),
    do: async ({ page }) => { await page.getByRole('button', { name: /^Small/ }).last().click(); await page.waitForTimeout(350); },
  },
  {
    name: 'app-sheet-refused', set: at('apps', { mercy: { acts: { ...acts, 'apps.permissions': broken } } }),
    do: async ({ page }) => { await page.getByRole('button', { name: /App number 1$/ }).first().click(); await page.waitForTimeout(350); },
  },
  {
    name: 'app-sheet-web', set: at('apps'), do: async ({ page }) => {
      await page.getByRole('button', { name: /App number 1$/ }).first().click();
      await page.getByRole('textbox', { name: 'File or web address' }).fill('https://example.org/a/very/long/address/that/goes/on');
      await page.waitForTimeout(350);
    },
  },
  {
    name: 'monitor-sheet-pixels', set: at('displays', { girni: { topics: { ...topics, displays: pixels }, caps: { mutter: false, x11: true, desktop: true } } }, 'girni'),
    do: async ({ page }) => { await page.getByRole('button', { name: /^Samsung/ }).last().click(); await page.waitForTimeout(350); },
  },
  {
    name: 'monitor-sheet-mirror', set: at('displays', { mercy: { topics: { ...topics, displays: mirrored } } }),
    do: async ({ page }) => { await page.getByRole('button', { name: /^LG/ }).last().click(); await page.waitForTimeout(350); },
  },
  {
    name: 'shortcut-alone', set: at('keyboard'), do: async ({ page }) => {
      await page.getByRole('button', { name: /^Move the window to workspace 1\b/ }).first().click();
      await page.getByRole('textbox', { name: 'Key' }).fill('q');
      await page.waitForTimeout(350);
    },
  },
  {
    name: 'shortcut-asked', set: at('keyboard'), do: async ({ page }) => {
      await page.getByRole('button', { name: /^Move the window to workspace 1\b/ }).first().click();
      await page.getByRole('button', { name: 'Super', exact: true }).click();
      await page.getByRole('textbox', { name: 'Key' }).fill('q');
      await page.getByRole('button', { name: 'Save' }).click();
      await page.waitForTimeout(350);
    },
  },
  { name: 'apps-icons', set: at('apps', { mercy: { acts: { ...acts, 'apps.icons': ({ ids }) => Object.fromEntries(ids.filter((_, i) => i % 3).map((id) => [id, ICON])) } } }) },
  // An app that can be a default of the PC, and is not yet.
  {
    name: 'app-sheet-default',
    set: at('apps', { mercy: { acts: { ...acts, 'settings.list': (args) => settings(args).map((r) => (r.id === 'default.browser'
      ? { ...r, options: [...r.options, { v: 'org.example.app1.desktop', label: 'App number 1' }] } : r)) } } }),
    do: async ({ page }) => { await page.getByRole('button', { name: /App number 1$/ }).first().click(); await page.waitForTimeout(350); },
  },
  // Opened in a browser: Telegram shows a PC that locks in the same way.
  ...['apps', 'windows', 'clipboard'].map((id) => ({
    name: `${id}-then-locked`, set: { path: ['mercy', 'settings', id], pcs: pcs() }, do: async ({ page, pcs: fakes }) => {
      if (id === 'clipboard') await button(page, 'Get from PC').click();
      await page.waitForTimeout(400);
      fakes.mercy.lock();
      await page.waitForTimeout(400);
      await page.keyboard.press('Escape');       // the sheet that asks for the PIN
      await page.waitForTimeout(400);
    },
  })),
  {
    name: 'keyboard-absent',
    set: at('keyboard', { mercy: { acts: { ...acts, 'settings.list': (args) => settings(args).map((r) => (r.id === 'custom' ? { ...r, absent: 'Only on GNOME' } : r)) } } }),
  },
];
