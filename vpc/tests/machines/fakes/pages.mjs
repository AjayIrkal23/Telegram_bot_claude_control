// One page of the app of a machine at the phone's or the computer's size, in the installed Chrome on this PC
// (test-machines.md 3, the case of every page): connects with a code once for each profile, opens the page, and tells
// what stood in the console, what the fit check found and what stands on it.
//   node pages.mjs '{"web", "host", "port", "pc", "page", "size", "code", "pin", "profile", "out"}'
import { createRequire } from 'node:module';

const job = JSON.parse(process.argv[2]);
const { chromium } = createRequire(`${job.web}/package.json`)('playwright');
const { chrome } = await import(`${job.web}/scripts/chrome.mjs`);
const { misfits } = await import(`${job.web}/scripts/misfits.mjs`);
const TABS = ['overview', 'screen', 'terminal', 'files'];
const [width, height, touch] = { phone: [390, 844, true], computer: [1440, 900, false] }[job.size];

const context = await chromium.launchPersistentContext(`${job.profile}/${job.size}`, {
  ...chrome, headless: true, viewport: { width, height }, hasTouch: touch, isMobile: touch, ignoreHTTPSErrors: true,
  // Pebble's root is new at each start; a service worker is fetched only with the flag, ignoreHTTPSErrors is not enough
  args: [`--host-resolver-rules=MAP ${job.host} 127.0.0.1:${job.port}`, '--ignore-certificate-errors'],
});
const page = context.pages()[0] ?? (await context.newPage());
const console_ = [];
page.on('console', (message) => message.type() === 'error' && console_.push(message.text()));
page.on('pageerror', (error) => console_.push(String(error.stack ?? error)));
try {
  await page.goto(`https://${job.host}/`);
  const code = page.getByRole('textbox', { name: 'Pairing code' });
  await page.waitForTimeout(1500);
  if (await code.isVisible()) {
    await code.fill(job.code);
    await page.getByRole('button', { name: 'Connect', exact: true }).click();
    await code.waitFor({ state: 'hidden', timeout: 20000 });
  }
  const path = TABS.includes(job.page) ? [job.pc, job.page] : [job.pc, 'settings', job.page];
  await page.evaluate((to) => {
    const state = { path: to, depth: 1 };
    history.pushState(state, '');
    dispatchEvent(new PopStateEvent('popstate', { state }));
  }, path);
  // a locked page shows little: unlock it, else its fit and console are those of the lock
  const unlock = page.getByRole('button', { name: `Unlock ${job.pc}`, exact: true });
  await page.waitForTimeout(1500);
  if (!(await page.getByRole('dialog').isVisible()) && (await unlock.first().isVisible())) await unlock.first().click();
  if (await page.getByRole('dialog').isVisible()) {
    await page.keyboard.type(job.pin, { delay: 60 });
    await page.keyboard.press('Enter');
    // the offer of a passkey lies over the page that is being unlocked
    const later = page.getByRole('button', { name: 'Not now', exact: true });
    await later.waitFor({ timeout: 8000 }).then(() => later.click(), () => {});
  }
  await page.waitForTimeout(2500);
  await page.screenshot({ path: `${job.out}/${job.size}.png` });
  console.log(JSON.stringify({
    size: job.size,
    locked: await unlock.first().isVisible(),
    console: console_,
    misfits: await page.evaluate(misfits, false),
    text: (await page.locator('main').first().innerText({ timeout: 5000 }).catch(() => '')).trim().slice(0, 400),
  }));
} catch (error) {
  await page.screenshot({ path: `${job.out}/${job.size}-failed.png` }).catch(() => {});
  const said = await page.locator('[role=alert]').allInnerTexts().catch(() => []);
  throw new Error(`${error.message.split('\n')[0]}; the page says: ${said.join(' ') || 'nothing'}; console: ${console_}`);
} finally {
  await context.close();
}
