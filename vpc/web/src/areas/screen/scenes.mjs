// Every state of the live screen for fit.mjs and look.mjs, with a drawn desktop in place of a frame. No PC, no direct path, no network.
const DESK = [['HDMI-2', 'TCL', 0], ['DP-4', 'Samsung', 1920], ['HDMI-3', 'LG', 3840]].map(([id, name, x]) => ({ id, name, x, y: 0, w: 1920, h: 1080, primary: id === 'DP-4' }));
const ONE = [{ id: 'DP-3', name: 'Dell', x: 0, y: 0, w: 1920, h: 1080, primary: true }];
const LONG = [
  { id: 'HDMI-A-1', name: 'ViewSonic VX3276-4K-mhd (HDMI-A-1)', x: 0, y: 200, w: 1080, h: 1920, primary: false },
  { id: 'DP-1', name: 'Philips Brilliance 499P9H (DP-1)', x: 1080, y: 0, w: 3840, h: 1080, primary: true },
  { id: 'DP-2', name: 'Built-in', x: 1080, y: 1080, w: 1920, h: 1200, primary: false },
];

/** Runs in the page: a desktop with windows and small text, as a JPEG. */
function drawDesktop([w, h]) {
  const canvas = Object.assign(document.createElement('canvas'), { width: w, height: h });
  const c = canvas.getContext('2d');
  const box = (color, ...at) => { c.fillStyle = color; c.fillRect(...at); };
  box('#2b3a55', 0, 0, w, h);
  box('#101318', 0, 0, w, 18);
  c.fillStyle = '#fff'; c.font = '11px sans-serif'; c.fillText('Activities', 10, 13); c.fillText('23 Dec 09:41', w / 2 - 30, 13);
  for (const [x, y, wide, high, title] of [[70, 50, w * 0.52, h * 0.7, 'report.txt'], [w * 0.5, h * 0.3, w * 0.44, h * 0.6, 'Files']]) {
    box('#d8dbe2', x, y, wide, 24); box('#fbfbfd', x, y + 24, wide, high);
    c.fillStyle = '#22262e'; c.font = 'bold 12px sans-serif'; c.fillText(title, x + 12, y + 16); c.font = '11px monospace';
    for (let line = 0; line * 16 < high - 40; line += 1) c.fillText(`${line + 1}  the quick brown fox jumps over the lazy dog`.slice(0, wide / 7), x + 12, y + 46 + line * 16);
  }
  box('#c22', 0, h - 4, 4, 4); box('#2c2', w - 4, h - 4, 4, 4);                    // two corners: nothing may be cut off
  return canvas.toDataURL('image/jpeg', 0.9).split(',')[1];
}
const POINTER = 'iVBORw0KGgoAAAANSUhEUgAAAAsAAAARCAYAAAAL4VbbAAAATElEQVR42q2SMQ4AIAgD_f-n0UESrdB2sCt3CZCOWBluYseG07FhSzhhKSBMhQpuhQ4uBQY_goIvge2Mqf6sD8whFbAbEv5WAbtgCE7a8eEffzZULAAAAABJRU5ErkJggg';

/** The PC's side of `/ws/screen`: says what the scene wants and sends the picture until the app has it. */
async function pc(page, { say = [], picture = true, size = [1280, 720], closed } = {}) {
  const jpeg = Buffer.from(await page.evaluate(drawDesktop, size), 'base64');
  const frame = Buffer.concat([Buffer.from([1, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0]), jpeg]);
  const lines = [];
  await page.routeWebSocket(/\/ws\/screen$/, (socket) => {
    lines.push(socket);
    socket.onMessage((text) => {
      const heard = JSON.parse(text);
      const tell = (message) => socket.send(JSON.stringify(message));
      // The PC answers "Only look" (`vpc/screen/input.py`, `give`); without this the switch would seem to do nothing.
      if (heard.t === 'give_control') tell({ t: 'control', granted: false, reason: 'view_only' });
      if (!heard.ticket) return;
      if (picture) {
        tell({ t: 'video', codec: 'jpeg', w: size[0], h: size[1], monitor: 'x', cursor: 'frame' });
        socket.send(frame);
      }
      setTimeout(() => { say.forEach(tell); if (closed) tell({ t: 'closed', reason: closed }); }, 150);
    });
  });
  return lines;
}
const go = (page, path) => page.evaluate((to) => { window.dispatchEvent(new PopStateEvent('popstate', { state: { path: to, depth: 1 } })); }, path);

/** `then` clicks on from the live picture. */
const scene = (name, { pcName = 'mercy', rows = pcName === 'mercy' ? DESK : ONE, set = {}, more = {}, then, wait, kept, live = true, ...how } = {}) => ({
  name, wait,
  set: {
    door: 'tg', path: [pcName, 'overview'], ...set,
    pcs: { [pcName]: { ...more, topics: { monitors: { rows }, ...more.topics }, caps: { rtc: false, ...more.caps }, acts: { 'screen.open': { ticket: 'T' }, ...more.acts } } },
  },
  do: async (stage) => {
    const { page } = stage;
    if (kept) await page.evaluate(([key, value]) => localStorage.setItem(key, JSON.stringify(value)), [`vpc-screen:${pcName}`, kept]);
    const lines = await pc(page, how);
    await go(page, [pcName, 'screen']);
    if (live) {
      await page.getByRole('img', { name: /, live$/ }).waitFor({ state: 'attached' });       // before that nobody says "Connecting…" either
      await page.getByText('Connecting…').waitFor({ state: 'detached' });
    }
    await page.waitForTimeout(250);
    await then?.({ ...stage, lines });
  },
});
const click = (name) => async ({ page }) => { await page.getByRole('button', { name, exact: true }).first().click(); };
const phone = { set: { size: 'phone' } };
const desk = { set: { size: 'desk', door: 'web' } };
const pointer = [{ t: 'cursor', png: POINTER, hx: 1, hy: 1 }, { t: 'pointer', x: 0.62, y: 0.4 }];
const more = async ({ page }) => { await page.getByRole('button', { name: 'More', exact: true }).click(); };
// No codec is shown while the chip is busy; `then` of the scene frees it, so that "Try again" finds one.
const noDecoder = () => {
  const read = window.createImageBitmap.bind(window);
  window.chipBusy = true;
  window.VideoDecoder = undefined;
  window.createImageBitmap = (...what) => (window.chipBusy ? Promise.reject(new Error('the chip is busy')) : read(...what));
};
const chipFree = async ({ page }) => { await page.getByText('cannot show').waitFor(); await page.evaluate(() => { window.chipBusy = false; }); };
// An Apple computer has the switch for its ⌘ key.
const MAC = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36';

export const scenes = [
  scene('live', { say: [{ t: 'pointer', x: 0.62, y: 0.4 }] }),
  scene('live-girni', { pcName: 'girni', say: pointer }),
  scene('live-touch', { ...phone, kept: { mode: 'touch' } }),
  scene('live-long', { rows: LONG, size: [1920, 540] }),
  scene('live-tall', { rows: [LONG[0]], size: [540, 960] }),
  scene('area-closed', { ...phone, say: [{ t: 'pointer', x: 0.3, y: 0.4 }], kept: { upright: 0, sideways: 0 } }),
  scene('closer', { ...phone, say: [{ t: 'pointer', x: 0.62, y: 0.4 }], kept: { upright: 0.25, sideways: 0 } }),
  scene('closer-corner', { ...phone, pcName: 'girni', say: [pointer[0], { t: 'pointer', x: 0.97, y: 0.94 }], kept: { upright: 0.25, sideways: 0 } }),
  scene('closer-off', { ...phone, kept: { upright: 0.25, sideways: 0, whole: true } }),
  scene('full-change', { then: async (stage) => {
    await stage.page.getByRole('button', { name: 'Full screen' }).click();
    stage.pcs.mercy.change({ id: 'c1', kind: 'rev', what: 'DNS of Home 5G', net: true, seconds_left: 47, state: 'pending', keep_act: 'change.keep_root' });
    await stage.page.waitForTimeout(400);
  } }),
  scene('home-picture', { then: async ({ page }) => {
    await page.waitForTimeout(300);
    await page.evaluate(() => { window.dispatchEvent(new PopStateEvent('popstate', { state: { path: [], depth: 1 } })); });
    await page.locator('[data-pic="home"] img').waitFor();
  } }),
  scene('question-picture', { then: async ({ page }) => {
    await page.waitForTimeout(300);
    await page.evaluate(() => { window.dispatchEvent(new PopStateEvent('popstate', { state: { path: [], depth: 1 } })); });
    await page.getByRole('button', { name: 'More for mercy', exact: true }).click();
    await page.getByRole('button', { name: 'Restart mercy', exact: true }).click();
    await page.locator('dialog [data-pic] img').waitFor();
  } }),
  scene('area-large', { ...phone, kept: { upright: 0.8, sideways: 0.8 } }),
  scene('area-least', { ...phone, kept: { upright: 0.15, sideways: 0.15 } }),
  scene('zoomed', { ...phone, say: [{ t: 'pointer', x: 0.3, y: 0.4 }], then: click('Larger') }),
  scene('drag-lock', { ...phone, then: click('Drag') }),
  scene('left-held', { ...phone, then: async ({ page }) => {
    const left = page.getByRole('button', { name: 'Left mouse button' });
    await left.evaluate((button) => { const { x, y } = button.getBoundingClientRect(); button.dispatchEvent(new PointerEvent('pointerdown', { pointerId: 1, pointerType: 'touch', bubbles: true, clientX: x + 20, clientY: y + 20 })); });
  } }),
  scene('left-handed', { ...phone, pcName: 'girni', more: { acts: { 'settings.list': [{ id: 'left', label: 'Left-handed', kind: 'toggle', value: true }] } } }),
  scene('full', { ...phone, then: click('Full screen') }),
  scene('keyboard', { ...phone, then: click('Keyboard') }),
  scene('keyboard-more', { ...phone, then: async (stage) => { await click('Keyboard')(stage); await click('More keys')(stage); await click('Ctrl')(stage); } }),
  scene('connecting', { live: false, picture: false }),
  scene('silent', { live: false, picture: false, then: async ({ page }) => { await page.getByText('has not answered').waitFor({ timeout: 12_000 }); } }),
  scene('locked', { closed: 'locked', then: async ({ page }) => { await page.getByText('desktop is locked').waitFor(); } }),
  scene('guard', { say: [{ t: 'control', granted: false, reason: 'face_guard' }] }),
  scene('view-only', { pcName: 'girni', say: [{ t: 'control', granted: false, reason: 'view_only' }] }),
  scene('local-user', { pcName: 'girni', say: [{ t: 'control', granted: false, reason: 'local_user' }] }),
  scene('others', { pcName: 'girni', say: [...pointer, { t: 'presence', local_input: true, idle_s: 0, locked: false }] }),
  scene('logout', { pcName: 'girni', closed: 'logout', then: async ({ page }) => { await page.getByText('Nobody is logged in').waitFor(); } }),
  scene('nobody', { pcName: 'girni', live: false, rows: [], more: { caps: { desktop: false } } }),
  scene('gone', { closed: 'monitor_gone', then: async ({ page, pcs }) => {
    pcs.mercy.options.acts['screen.open'] = () => { throw { code: 'not_found', msg: 'This monitor is not connected any more.' }; };
    await page.getByText('not connected any more').waitFor();
  } }),
  scene('refused', { live: false, more: { acts: { 'screen.open': () => { throw { code: 'busy', msg: '4 screens are open already. Close one first.' }; } } } }),
  // The monitor is gone and there is no other one to take.
  scene('gone-only', { pcName: 'girni', closed: 'monitor_gone', then: async ({ page, pcs }) => {
    pcs.girni.options.acts['screen.open'] = () => { throw { code: 'not_found', msg: 'This monitor is not connected any more.' }; };
    await page.getByText('not connected any more').waitFor();
  } }),
  // He did not unlock when the screen asked for it.
  scene('app-locked-over', { live: false, more: { acts: { 'screen.open': () => { throw { code: 'cancelled', msg: 'Not unlocked.' }; } } } }),
  // A browser that shows none of the codecs, in Telegram and outside.
  scene('no-codec', { live: false, set: { size: 'phone', door: 'web', init: noDecoder }, then: chipFree }),
  scene('no-codec-telegram', { live: false, set: { size: 'phone', init: noDecoder }, then: chipFree }),
  scene('app-locked', { then: async ({ page, pcs }) => { pcs.mercy.lock(); await page.getByRole('dialog').waitFor(); } }),
  scene('app-locked-no', { live: false, more: { unlocked: false }, then: async ({ page }) => { await page.getByRole('button', { name: 'Close' }).click(); await page.waitForTimeout(300); } }),
  scene('offline', { then: async ({ pcs, lines }) => { pcs.mercy.online = false; pcs.mercy.drop(); lines.forEach((line) => line.close()); }, wait: 2600 }),
  scene('loading', { live: false, rows: undefined, more: { topics: { monitors: undefined } }, wait: 600 }),
  scene('all', { then: async ({ page }) => {
    await page.getByRole('button', { name: /Choose another monitor/ }).or(page.getByRole('button', { name: 'All', exact: true })).first().click();
    const all = page.getByRole('dialog').getByRole('button', { name: 'All', exact: true });
    if (await all.count()) await all.click();
    await page.getByRole('button', { name: 'Open TCL' }).waitFor();
  } }),
  scene('monitors', { ...phone, rows: LONG, then: async ({ page }) => { await page.getByRole('button', { name: /Choose another monitor/ }).click(); } }),
  scene('keys', { ...phone, then: click('Keys') }),
  scene('keys-held', { ...phone, pcName: 'girni', say: [{ t: 'control', granted: false, reason: 'view_only' }], then: async (stage) => { await stage.page.getByText('Looking only.').waitFor(); await click('Keys')(stage); } }),
  scene('fingers', { ...phone, then: async (stage) => { await more(stage); await stage.page.getByRole('button', { name: /^Fingers/ }).click(); } }),
  scene('more', { ...phone, then: more }),
  scene('more-girni', { ...phone, pcName: 'girni', then: more }),
  scene('clipboard', { ...phone, then: click('Clipboard') }),
  scene('clipboard-copied', { ...phone, then: async (stage) => {
    await click('Clipboard')(stage);
    await click('Copy from mercy')(stage);
    stage.lines.at(-1).send(JSON.stringify({ t: 'clip', text: '/home/mercy/CODE_FILES/a-very-long-folder-name-that-does-not-end/report-2026-12-23-final.txt\nsecond line' }));
    await stage.page.getByLabel('Clipboard of mercy').waitFor();
  } }),
  scene('paste-lines', { then: async ({ page }) => {
    await page.getByLabel('Keyboard of mercy').evaluate((field) => {
      const event = Object.assign(new Event('paste', { bubbles: true, cancelable: true }), { clipboardData: { getData: () => 'cd /srv\nrm -r old\nls -la' } });
      field.dispatchEvent(event);
    });
    await page.getByText('Paste 3 lines?').waitFor();
  } }),
  scene('desk-typing', { ...desk, then: async ({ page }) => { await page.getByText('Click to control mercy').click(); await page.mouse.move(700, 420); } }),
  scene('desk-telegram', { set: { size: 'desk' }, pcName: 'girni', say: pointer, then: async ({ page }) => { await page.getByText('Click to control girni').click(); } }),
  scene('desk-full', { ...desk, then: async ({ page }) => { await page.getByRole('button', { name: 'Full screen' }).click(); await page.waitForTimeout(300); await page.getByText('Click to control mercy').click(); } }),
  scene('desk-narrow', { set: { size: { width: 480, height: 690 } }, then: async ({ page }) => { await page.getByText('Click to control mercy').click(); } }),
  scene('desk-panel-least', { ...desk, kept: { panel: 240 } }),
  scene('desk-panel-most', { ...desk, kept: { panel: 480 } }),
  scene('desk-mac', { set: { ...desk.set, agent: MAC } }),
];
