// One stand-in of the setup program with one browser window, for look.mjs: opens a state, hears what the page sends, and
// what goes wrong there. Several of them work side by side. Not shipped.
import { spawn } from 'node:child_process';
import { join } from 'node:path';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';

import { moves } from '../../web/qa/steps/setup.mjs';

const here = fileURLToPath(new URL('.', import.meta.url));
export const PHONE = { width: 360, height: 780 };
const QUIET = ['state', 'progress', 'tests', 'log'];                 // what the page asks by itself
const words = (body) => Object.entries(body).map(([key, value]) => (value && typeof value === 'object' ? key
  : ['id', 'what', 'purge', 'again'].includes(key) ? String(value) : key)).join(' ');

/** `log` is shared: faults, the texts that were seen, and the functions of the page that ran. */
export async function bench(browser, log) {
  const program = spawn('python3', ['-B', join(here, 'standin.py')], { stdio: ['pipe', 'pipe', 'pipe'] });
  createInterface({ input: program.stderr }).on('line', (line) => line.includes('ZeroDivisionError') || console.error(line)); // `breaks`
  let faults = [], shaken = false;
  const lines = createInterface({ input: program.stdout })[Symbol.asyncIterator]();
  const tell = async (word) => {
    program.stdin.write(`${word}\n`);
    const { value = 'fault the stand-in has ended' } = await lines.next();
    if (value.startsWith('fault')) throw new Error(`${word.slice(0, 80)}: ${value}`);
    return value;
  };
  const values = JSON.parse(await tell('values'));
  let context = null, page = null, sent = [];

  async function keep() {
    if (!page) return;
    for (const { url, functions } of await page.coverage.stopJSCoverage()) {
      const file = url.split('/').pop();
      if (!file.endsWith('.js')) continue;
      for (const one of functions) {
        const [{ startOffset, count }] = one.ranges;
        const key = `${file}:${startOffset}`;
        log.ran.set(key, (log.ran.get(key) || 0) + count);
      }
    }
    await context.close();
    page = null;
  }

  return {
    tell, values,
    sent: () => sent,
    /** What stands there now, for the sentences that have to be seen; no secret stands there in clear. */
    async seen(state) {
      const text = await page.evaluate(() => [document.querySelector('main').innerText,
        ...[...document.querySelectorAll('input')].map((one) => one.placeholder)].join('\n'));
      log.seen.add(text.replace(/\s+/g, ' '));
      const open = await page.evaluate((secrets) => [...document.querySelectorAll('input')].filter((one) => one.offsetParent
        && secrets.includes(one.value) && !one.classList.contains('dots') && one.type !== 'password').map((one) => one.id),
      Object.entries(values).filter(([name]) => name !== 'host').map(([, value]) => value));
      if (open.length && !text.includes('Hide')) faults.push(`${state}: the secret in ${open} stands there in clear`);
      for (const [name, value] of Object.entries(values)) {
        if (name !== 'host' && text.includes(value)) faults.push(`${state}: the page shows ${name}`);
      }
    },
    fault: (text) => faults.push(text),
    /** The end of a job. False: the network of this PC changed meanwhile, which cuts every request; it is done again. */
    done() {
      if (!shaken) log.faults.push(...faults);
      const good = !shaken;
      [faults, shaken] = [[], false];
      return good;
    },
    async open(state) {
      await keep();
      const url = await tell(`scene ${JSON.stringify(state.scene)}`);
      context = await browser.newContext({ viewport: PHONE, reducedMotion: 'reduce' });
      await context.grantPermissions(['clipboard-read', 'clipboard-write']);
      page = await context.newPage();
      page.setDefaultTimeout(6000);
      if (state.clock) await page.clock.install();
      await page.coverage.startJSCoverage({ resetOnNavigation: false });
      sent = [];
      const fault = (text) => faults.push(`${state.id}: ${text}`);
      page.on('requestfailed', (request) => {
        shaken ||= /ERR_NETWORK_CHANGED/.test(request.failure()?.errorText);
      });
      page.on('console', (message) => ['error', 'warning'].includes(message.type()) && fault(`console: ${message.text()}`));
      page.on('pageerror', (error) => fault(`error: ${error.message}`));
      page.on('request', (request) => {
        const at = new URL(request.url());
        if (at.protocol !== 'data:' && at.origin !== new URL(url).origin) fault(`a request to ${at.origin}`);
        const name = at.pathname.replace('/api/', '');
        if (at.pathname.startsWith('/api/') && !QUIET.includes(name)) sent.push(`${name} ${words(request.postDataJSON() || {})}`.trim());
        if (name === 'log') sent.push('log');
      });
      await page.goto(url);
      await page.waitForFunction(() => document.querySelector('main').dataset.page !== 'loading');
      const m = moves(page, values, tell);
      await state.go(m);
      return page;
    },
    async close() {
      await keep();
      program.stdin.end('end\n');
    },
  };
}
