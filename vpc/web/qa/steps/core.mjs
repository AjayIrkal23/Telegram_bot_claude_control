// What no scene of the core shows by a press: the keys of the list of shortcuts, what the browser itself tells the page, and what the
// page does when the browser loses its database. Each step waits for what he would see: a step that was taken is a proof.
import { readFileSync } from 'node:fs';
import { button, held, hold, proves, typePin } from '../../scripts/hands.mjs';

const step = (scene, run) => Object.assign((...given) => run(...given), { scene });       // one run may serve several scenes
const at = (page, path) => page.waitForFunction((want) => JSON.stringify(history.state?.path) === want, JSON.stringify(path), { timeout: 5000 });
const key = async (page, ...keys) => {
  await page.evaluate(() => document.activeElement?.blur());
  for (const one of keys) await page.keyboard.press(one);
};
/** Where the scene `paired` stands. */
const PAGE =['girni', 'settings', 'paired'];
const shortcut = (words, run) => [`src/core/shell/useKeys.ts#shortcuts/shortcuts.${words}[0]`, step('paired', run)];
const tell = (scene, what) => step(scene, (page) => page.evaluate(what));
/** The page once more, with something put into the browser before its own script runs. */
const anew = async (page, before = () => {}) => { await page.addInitScript(before); await page.reload(); await page.waitForSelector('#root > *'); };
/** One run of the hand that reaches several places of the core. */
const each = (places, scene, run) => Object.fromEntries(places.map((place) => [`src/core/${place}${place.endsWith(']') ? '' : '[0]'}`, step(scene, run)]));
const gone = (what) => what.waitFor({ state: 'detached' });
const enter = async (page, field, text) => { await field.fill(text); await field.press('Enter'); };
const signIn = async (page) => { await page.locator('input[name=username]').fill('ajay'); await enter(page, page.locator('input[name=password]'), 'correct horse battery staple'); };
const retry = async (page) => { await button(page, 'Try again').click(); await gone(button(page, 'Try again')); };
/** The row "Unlock with fingerprint" of This app, which only a phone has: its switch asks for the PIN once more. */
const quicker = (says, before = () => {}) => step('app-telegram', async (page, { pcs }) => {
  const toggle = page.getByRole('switch', { name: 'Unlock with fingerprint' });
  if (!await toggle.count()) return;
  await toggle.click();
  await button(page, 'Switch on').waitFor();
  before(pcs.mercy);
  await typePin(page);
  await button(page, 'Switch on').click();
  await page.getByText(says).waitFor();
});
/** In the page: girni was called `oldname`, and `names` have unsaved texts, in the database that areas/code makes. */
const keptUnder = async (names) => {
  const done = (request) => new Promise((good, bad) => { request.onsuccess = () => good(request.result); request.onerror = () => bad(request.error); });
  const keys = (await done(indexedDB.open('vpc', 1))).transaction('keys', 'readwrite').objectStore('keys');
  await done(keys.put('oldname', (await done(keys.getAllKeys())).find((one) => /^name:pc-girni/.test(one))));
  for (const name of names) {
    const request = indexedDB.open(`vpc-drafts-${name}`, 1);
    request.onupgradeneeded = () => request.result.createObjectStore('drafts');
    const base = await done(request);
    await done(base.transaction('drafts', 'readwrite').objectStore('drafts').put(`text of ${name}`, '/home/ajay/notes.md'));
    base.close();
  }
};
/** A PC that got another name since the last visit (contracts 27.8): what was kept under the old one goes over. */
const renamed = (names) => step('app-browser', async (page) => {
  await page.evaluate(keptUnder, names);
  await anew(page);
  await page.waitForFunction(async () => !(await indexedDB.databases()).some(({ name }) => name === 'vpc-drafts-oldname'), null, { timeout: 5000 });
});

export const steps = {
  ...Object.fromEntries([
    shortcut('Ctrl K or /', async (page) => {
      await key(page, 'Control+k');
      await page.getByRole('searchbox').waitFor();
      await page.keyboard.press('Escape');
      await page.getByRole('searchbox').waitFor({ state: 'detached' });
      await key(page, '/');
      await page.getByRole('searchbox').waitFor();
    }),
    shortcut('1, 2', async (page) => {
      for (const [one, pc] of [['1', 'mercy'], ['2', 'girni']]) { await key(page, one); await at(page, [pc, ...PAGE.slice(1)]); }
    }),
    shortcut('g then o s t f c', async (page) => {
      for (const [letter, name] of [['o', 'overview'], ['c', 'settings'], ['f', 'files'], ['s', 'screen'], ['t', 'terminal']]) {
        await key(page, 'g', letter);
        await at(page, ['girni', name]);
      }
    }),
    shortcut('g then h', async (page) => { await key(page, 'g', 'h'); await at(page, []); }),
    shortcut('Esc or Alt ←', async (page) => {
      for (const one of ['Escape', 'Alt+ArrowLeft']) {
        await key(page, 'g', 'o');
        await at(page, ['girni', 'overview']);
        await key(page, one);
        await at(page, PAGE);
      }
    }),
    shortcut('Shift L', async (page) => { await key(page, 'Shift+L'); await page.getByText('Lock everything on').waitFor(); }),
    shortcut('?', async (page) => { await key(page, '?'); await at(page, ['girni', 'settings', 'app']); }),
  ]),
  // The page of the worker while the PC does not answer, as sw.js fills it: its link loads the address that he wanted.
  'public/offline.html#plain/a[0]': step('app-browser', async (page) => {
    const html = readFileSync(new URL('../../public/offline.html', import.meta.url), 'utf8').replaceAll('%WHY%', 'silent').replaceAll('%PC%', 'mercy').replaceAll('%OTHERS%', '')
      .replace('%LIGHT%', '--page:#fff;--text:#111;--hint:#555;--soft:#eee;--corner:12px').replace('%DARK%', '');
    const { origin } = new URL(page.url());
    let asked = 0;
    // Of the whole browser, because its worker asks for the page in its place.
    await page.context().route(`${origin}/`, (route) => { asked += 1; return route.fulfill({ contentType: 'text/html', body: html }); });
    await page.goto(`${origin}/`);
    await page.getByRole('link', { name: 'Try again' }).click();
    for (let i = 0; i < 20 && asked < 2; i += 1) await page.waitForTimeout(100);
    if (asked < 2) throw new Error('"Try again" loads nothing');
  }),
  'src/core/net/link.ts#top/window.on:online[0]': tell('paired', () => window.dispatchEvent(new Event('online'))),
  'src/core/pwa/worker.ts#startWorker/navigator.serviceWorker.on:message[0]': step('app-browser', async (page) => {
    await page.evaluate(() => navigator.serviceWorker.dispatchEvent(new MessageEvent('message', { data: { t: 'open', to: `${location.origin}/?pc=mercy&view=activity` } })));
    await at(page, ['mercy', 'settings', 'activity']);
  }),
  'src/core/shell/install.ts#catchInstall/window.on:appinstalled[0]': tell('offer-install', () => window.dispatchEvent(new Event('appinstalled'))),
  'src/core/shell/newBuild.ts#watchBuild/window.on:vite:preloadError[0]': tell('app-browser', () => window.dispatchEvent(new Event('vite:preloadError', { cancelable: true }))),
  "src/core/shell/theme.ts#startTheme/window.matchMedia?.('(prefers-color-scheme: dark)').on:change[0]": step('app-browser', (page) => page.emulateMedia({ colorScheme: 'dark' })),
  'src/core/shell/view.ts#startView/seen.on:resize[0]': step('paired', (page) => page.setViewportSize({ width: page.viewportSize().width, height: 500 })),
  'src/core/state/hold.ts#holdPage/window.on:beforeunload[0]': step('change', async (page) => {
    if (await page.evaluate(() => window.dispatchEvent(new Event('beforeunload', { cancelable: true })))) throw new Error('closing the page does not ask although a change waits');
  }),
  'src/core/state/visible.ts#top/document.on:visibilitychange[0]': tell('paired', () => document.dispatchEvent(new Event('visibilitychange'))),
  'src/core/net/follow.ts#moveDrafts/write.objectStore(STORE).add(texts[i], path).onerror[0]': renamed(['oldname', 'girni']),      // the same file in both: the newer text stays
  'src/core/net/follow.ts#drafts/request.onupgradeneeded[0]': renamed(['oldname']),
  // Enter in a field does what the button beside it does.
  ...each(['act/AskSheet.tsx#AskSheet/form.onSubmit'], 'ask-pin', async (page) => {
    await enter(page, page.getByLabel('PIN of the device'), '0000');
    await gone(page.getByText('Type the PIN of the device', { exact: false }));
  }),
  ...each(['act/Welcome.tsx#Name/form.onSubmit'], 'connect-named', async (page) => {
    await enter(page, page.locator('dialog[open]').getByLabel('Name'), 'Laptop at home');
    await gone(page.getByText('Name this browser'));
  }),
  ...each(['kit/Button.tsx#HoldButton/form.onSubmit'], 'hold', async (page) => {
    const field = page.getByLabel(/or type girni/);                   // not on a phone
    if (!await field.count()) return;
    await enter(page, field, 'girni');
    await page.getByText('for this one step').waitFor();
  }),
  ...each(['kit/Fields.tsx#TextRow/form.onSubmit', 'settings/SettingRows.tsx#OneRow/TextRow.onSave[0]', 'settings/SettingRows.tsx#OneRow/TextRow.onSave[1]'], 'kit-rows', async (page, { settle }) => {
    for (const [label, text] of [['Text size', '1.5'], ['Overview key', 'Super_R']]) { await enter(page, page.getByRole('textbox', { name: label }), text); await settle(); }
  }),
  ...each(['pages/Paired.tsx#Devices/TextRow.onSave'], 'paired', async (page) => {
    await button(page, 'More for Chrome on Windows').click();
    await enter(page, page.locator('dialog[open]').getByLabel('Name'), 'Laptop at home');
  }),
  ...each(['kit/SearchField.tsx#SearchField/form.onSubmit', 'search/SearchPage.tsx#Open/SearchField.onSubmit'], 'search', async (page) => { await page.getByRole('searchbox').press('Enter'); await gone(page.getByRole('searchbox')); }),
  ...each(['search/SearchPage.tsx#Open/dialog.onCancel'], 'search', async (page) => {       // the first Escape is the browser's: it empties the field
    for (let i = 0; i < 2; i += 1) await page.keyboard.press('Escape');
    await gone(page.getByRole('searchbox'));
  }),
  ...each(['login/LoginPage.tsx#Form/form.onSubmit'], 'login', async (page) => { await signIn(page); await page.getByText('CPU').first().waitFor(); }),
  ...each(['login/LoginPage.tsx#Asked/Form.onDone'], 'login-sheet', async (page) => { await signIn(page); await gone(page.locator('input[name=password]')); }),
  ...each(['login/LoginPage.tsx#LoginPage/Button.onClick'], 'login', async (page) => {
    for (const name of ['Another way in', 'Back', 'Show']) await button(page, name).last().click();
  }),
  ...each(['login/FirstControl.tsx#ByCode/form.onSubmit', 'login/FirstControl.tsx#ByCode/textarea.onChange'], 'login-first-control', async (page) => {
    await button(page, 'I have a code').click();
    await page.getByLabel('Pairing code').fill('A'.repeat(26));
    await button(page, 'Connect').click();
    await page.locator('dialog[open]').getByRole('alert').waitFor();
  }),
  ...each(['settings/ListRow.tsx#Editor/SearchField.onChange'], 'kit-lists', async (page) => {
    await page.getByText('Fonts').click();
    await page.getByPlaceholder('Find').fill('Font 11');
    await gone(page.getByText('Font 3', { exact: true }));
  }),
  ...each(['settings/ListRow.tsx#ListRow/Editor.onSave', 'settings/ListRow.tsx#Editor/Button.onClick[1]', 'settings/ListRow.tsx#Editor/form.onSubmit', 'settings/ListRow.tsx#Editor/input.onChange',
    'settings/SettingRows.tsx#OneRow/ListRow.onSave'], 'kit-lists', async (page) => {
    await page.getByText('Folders').click();
    await enter(page, page.getByLabel('Add to Folders'), '/srv');
    await button(page, 'Save').click();
    await gone(page.locator('dialog[open]'));
  }),
  // What a finger and a mouse do besides a press.
  ...each(['kit/Lists.tsx#KeyRow/button.onContextMenu'], 'kit-keys', async (page) => {
    const opens = await page.locator('[role=toolbar] button').first().evaluate((one) => one.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true })));
    if (opens) throw new Error('a long press on a key opens the menu of the browser');
  }),
  ...each(['kit/Slider.tsx#SliderRow/input.onPointerDown', 'kit/Slider.tsx#SliderRow/input.onPointerUp', 'kit/Slider.tsx#SliderRow/input.onBlur'], 'kit-rows', async (page, { settle }) => {
    const slider = page.getByRole('slider', { name: 'Warmth' });
    await slider.scrollIntoViewIfNeeded();
    const { x, y, width, height } = await slider.boundingBox();
    await page.mouse.move(x + width / 3, y + height / 2);
    await page.mouse.down();
    await page.mouse.move(x + width * 0.8, y + height / 2, { steps: 4 });
    await page.mouse.up();
    await settle();
    await slider.evaluate((input) => input.blur());
  }),
  ...each(['act/ask.tsx#Hold/Sheet.onClose', 'kit/Sheet.tsx#Open/dialog.onCancel'], 'hold', async (page) => { await page.keyboard.press('Escape'); await gone(held(page)); }),
  // The PIN when something stands in its way.
  ...each(['act/ask.tsx#Proving/ProofSheet.onError'], 'hold', async (page, { pcs }) => {
    pcs.girni.options.acts['power.reboot'] = () => { throw { code: 'failed', msg: 'That did not work.' }; };      // what vpc-root answers
    await page.waitForTimeout(300);
    await hold(page);
    await page.getByText('for this one step').waitFor();
    await typePin(page);
    await proves(page).click();
    await page.getByText('girni did not restart. Try again.').waitFor();
  }),
  ...each(['act/unlock.tsx#UnlockSheet/NewPin.onDone'], 'unlock-no-pin', async (page) => {
    for (const next of ['Next', 'Set PIN']) { await typePin(page, '135791'); await button(page, next).click(); }
    await page.getByText('girni has a PIN now.').waitFor();
  }),
  ...each(['act/unlock.tsx#UnlockSheet/ProofSheet.onError'], 'app-locked', async (page, { pcs }) => {
    await page.getByRole('button', { name: /^Unlock / }).first().click();
    pcs.mercy.pin = null;                                              // taken away at the PC meanwhile
    await typePin(page);
    await page.locator('dialog[open]').getByRole('button', { name: /^Unlock / }).click();
    await page.getByText('mercy has no PIN yet.', { exact: false }).waitFor();
  }),
  ...each(['act/unlock.tsx#UnlockSheet/ProofSheet.onOldToken'], 'app-finger', async (page, { pcs }) => {
    if (!await page.evaluate(() => navigator.maxTouchPoints)) return;
    pcs.mercy.devices.forEach((device) => { device.bio = 'another'; });
    pcs.mercy.lock();
    await button(page, 'Use fingerprint').click();
    await page.getByText('Type the PIN once', { exact: false }).waitFor();
  }),
  'src/core/act/unlock.tsx#PinOnce/ProofSheet.onProof[0]': quicker('Next time your fingerprint unlocks mercy.'),
  'src/core/act/unlock.tsx#PinOnce/ProofSheet.onError[0]': quicker('No PIN yet', (fake) => { fake.pin = null; }),
  // A PC that says nothing: "Try again" asks it once more.
  ...each(['login/LoginSection.tsx#LoginSection/Loading.onRetry'], 'app-silent', retry),
  ...each(['pages/Activity.tsx#Log/Loading.onRetry'], 'activity-silent', retry),
  ...each(['settings/SettingRows.tsx#SettingRows/Loading.onRetry'], 'kit-rows-silent', retry),
  ...each(['pwa/Install.tsx#InstallRow/Button.onClick'], 'app-install', async (page) => {
    await button(page, 'Install').click();
    await page.waitForFunction(() => window.asksToInstall);
  }),
  // A new version while a change waits: he has said yes, so the browser does not ask a second time. The answer 204 keeps the page.
  ...each(['shell/newBuild.ts#loadAgain/window.on:beforeunload'], 'new-version-app', async (page, { pcs }) => {
    pcs.mercy.change({ id: 'c1', kind: 'rev', what: 'DNS of Home 5G', net: false, seconds_left: 47, state: 'pending', keep_act: 'change.keep_root' });
    await page.getByRole('button', { name: /Keep on/ }).waitFor();
    await button(page, 'Update now').click();
    let asked = 0;
    await page.context().route(`${new URL(page.url()).origin}/`, (route) => { asked += 1; return route.fulfill({ status: 204 }); });
    await page.locator('dialog[open] [data-answer]').click();
    for (let i = 0; i < 20 && !asked; i += 1) await page.waitForTimeout(100);
    if (!asked) throw new Error('"Update now" loads nothing');
  }),
  // The browser closes the database under the page: the next thing that is kept opens it again.
  'src/core/net/keyring.ts#open/request.result.onclose[0]': step('app-browser', async (page) => {
    await anew(page, () => {
      const { open } = IDBFactory.prototype;
      IDBFactory.prototype.open = function first(name, ...rest) {
        const request = open.call(this, name, ...rest);
        if (name === 'vpc') request.addEventListener('success', () => { window.itsKeys ??= request.result; });
        return request;
      };
    });
    await page.waitForFunction(() => window.itsKeys);
    await page.evaluate(() => { window.itsKeys.close(); window.itsKeys.dispatchEvent(new Event('close')); });
  }),
  // A database that a newer version of the app has made cannot be opened: that of the keys, and that of the unsaved texts of a PC.
  'src/core/net/keyring.ts#open/request.onerror[0]': step('app-browser', (page) => anew(page, () => { indexedDB.open('vpc', 99).onsuccess = ({ target }) => target.result.close(); })),
  'src/core/net/follow.ts#done/request.onerror[0]': step('app-browser', async (page) => {
    await page.evaluate(keptUnder, []);
    await page.evaluate(() => new Promise((good) => { indexedDB.open('vpc-drafts-oldname', 99).onsuccess = ({ target }) => { target.result.close(); good(); }; }));
    await anew(page);
  }),
};
