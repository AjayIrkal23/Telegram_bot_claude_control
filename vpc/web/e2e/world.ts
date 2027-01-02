// What a scenario says (tests.md 2). Every test gets a stack of its own (vpc/tests/e2e/stack.py: front, doors, agents
// and vpc-roots in test mode) and a Chrome that takes the names of its PCs to it, and to nothing else.
// A scenario is e2e/<two digits>-<name>.spec.ts; `test.use({ pcs: ['girni'] })` gives it one or three PCs.
import { type Browser, type BrowserContextOptions, type BrowserType, expect, type Page, test as base } from '@playwright/test';
import { type ChildProcessByStdio, spawn } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { type AddressInfo, connect, createServer } from 'node:net';
import { dirname, join } from 'node:path';
import { createInterface } from 'node:readline';
import type { Readable, Writable } from 'node:stream';
import { chrome } from '../scripts/chrome.mjs';
import { telegramClient } from './telegram.ts';

export { expect };

const VPC = join(import.meta.dirname, '../..');
const PHONE = 'Mozilla/5.0 (Linux; Android 16; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Mobile Safari/537.36';

export type Size = 'phone' | 'desk';
const SIZES: Record<Size, BrowserContextOptions> = {
  phone: { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, userAgent: PHONE },
  desk: { viewport: { width: 1440, height: 900 } },
};
type Look = { size?: Size; theme?: 'light' | 'dark'; in?: Page };
export type PcAbout = { host: string; shared: boolean; dir: string; exec_log: string; acts_log: string; screen_log: string; fixtures: string };
export type About = { port: number; clock: string; pin: string; telegram: string; push: string; spki: string; pcs: Record<string, PcAbout> };

/** The lines of a log with one JSON value each. */
const lines = <T>(path: string): T[] => (existsSync(path) ? readFileSync(path, 'utf8').split('\n').filter(Boolean).map((line) => JSON.parse(line) as T) : []);

export class World {
  readonly about: About;
  readonly #stack: ChildProcessByStdio<Writable, Readable, null>;
  readonly #answers: AsyncIterator<string>;
  readonly #chromium: BrowserType;
  readonly #browser: Browser;
  readonly #others: (() => Promise<void>)[] = [];
  #turn: Promise<unknown> = Promise.resolve();

  private constructor(about: About, stack: ChildProcessByStdio<Writable, Readable, null>, answers: AsyncIterator<string>, chromium: BrowserType, browser: Browser) {
    this.about = about;
    this.#stack = stack;
    this.#answers = answers;
    this.#chromium = chromium;
    this.#browser = browser;
  }

  /** `joined`: the PCs are on each other's lists as after a joining. `spare`: PCs that `add` switches on later. */
  static async start(pcs: string[], chromium: BrowserType, { joined = false, spare = [] as string[] } = {}): Promise<World> {
    const built = process.env.VPC_E2E!;
    const args = ['-B', join(VPC, 'tests/e2e/stack.py'), '--web', join(built, 'dist'), '--fixtures', join(built, 'fixtures'), '--pcs', pcs.join(','),
      '--spare', spare.join(','), ...(joined ? ['--joined'] : [])];
    const stack = spawn(join(VPC, '.venv/bin/python'), args, { stdio: ['pipe', 'pipe', 'inherit'] });
    const answers = createInterface({ input: stack.stdout })[Symbol.asyncIterator]();
    const first = await answers.next();
    if (first.done) throw new Error('the stack did not come up: see its words above');
    const about = JSON.parse(first.value) as About;
    return new World(about, stack, answers, chromium, await World.#chrome(chromium, about, about.port));
  }

  /** A Chrome whose PCs lie behind `port` of this machine, and which knows no other name. */
  static #chrome(chromium: BrowserType, about: About, port: number) {
    const names = Object.values(about.pcs).map(({ host }) => `MAP ${host} 127.0.0.1:${port}`);
    return chromium.launch({
      ...chrome,
      args: [`--host-resolver-rules=${[...names, 'MAP * ~NOTFOUND', 'EXCLUDE 127.0.0.1'].join(', ')}`, `--ignore-certificate-errors-spki-list=${about.spki}`],
    });
  }

  async close() {
    for (const end of this.#others) await end();
    await this.#browser.close();
    this.#stack.stdin.end();                    // the sign for it to take everything down
    if (this.#stack.exitCode === null) await new Promise((done) => { this.#stack.once('exit', done); });
  }

  /** A browser of its own that the front sees coming from `address`, another one of this machine, as from another place. */
  async openFrom(address: string, pc: string, { size = 'desk', theme = 'light' }: Look = {}) {
    const relay = createServer((from) => {
      const to = connect({ host: '127.0.0.1', port: this.about.port, localAddress: address });
      from.pipe(to).pipe(from);
      from.on('error', () => to.destroy());
      to.on('error', () => from.destroy());
    });
    await new Promise<void>((done) => { relay.listen(0, '127.0.0.1', done); });
    const browser = await World.#chrome(this.#chromium, this.about, (relay.address() as AddressInfo).port);
    this.#others.push(async () => { await browser.close(); relay.close(); });
    const context = await browser.newContext({ ...SIZES[size], colorScheme: theme, ignoreHTTPSErrors: true });
    return this.open(pc, { in: await context.newPage() });
  }

  /** One order to the running stack (vpc/tests/e2e/orders.py); they take turns. */
  tell<T = unknown>(order: object): Promise<T> {
    const answer = this.#turn.then(async () => {
      this.#stack.stdin.write(`${JSON.stringify(order)}\n`);
      const { done, value } = await this.#answers.next();
      if (done) throw new Error('the stack has ended');
      const { data, error } = JSON.parse(value) as { data?: T; error?: string };
      if (error !== undefined) throw new Error(`${JSON.stringify(order)}: ${error}`);
      return data as T;
    });
    this.#turn = answer.catch(() => {});
    return answer;
  }

  url(pc: string, path = '/') { return `https://${this.about.pcs[pc].host}${path}`; }

  /** A browser of its own (a new device) on the page of `pc`; with `in`, that browser goes there. */
  async open(pc: string, { size = 'phone', theme = 'light', in: page }: Look = {}): Promise<Page> {
    const there = page ?? await this.#page(size, theme);
    await there.goto(this.url(pc));
    await there.locator('#root > *').first().waitFor();
    return there;
  }

  /** The page inside Telegram, with `init_data` that the test key signed; its fingerprint keeps one value (telegram.ts). */
  async openTelegram(pc: string, { size = 'phone', theme = 'light', in: page }: Look = {}): Promise<Page> {
    const there = page ?? await this.#page(size, theme);
    if (!page) await there.addInitScript(telegramClient);
    const launch = new URLSearchParams({
      tgWebAppData: await this.tell<string>({ do: 'init_data' }), tgWebAppVersion: '9.6',
      tgWebAppPlatform: size === 'phone' ? 'android' : 'tdesktop', tgWebAppThemeParams: '{}',
    });
    await there.goto(this.url(pc, `/tg/#${launch}`));
    await there.locator('#root > *').first().waitFor();
    return there;
  }

  async #page(size: Size, theme: 'light' | 'dark') {
    const context = await this.#browser.newContext({ ...SIZES[size], colorScheme: theme, ignoreHTTPSErrors: true });
    return context.newPage();
  }

  /** On the page that asks for a code: the code that `vpc pair` at that PC shows. */
  async pairByCode(page: Page, pc: string) {
    const { code } = await this.admin<{ code: string }>(pc, 'pair');
    await page.getByLabel('Pairing code').fill(code);
    await page.getByRole('button', { name: 'Connect', exact: true }).click();
    await expect(page.getByLabel('Pairing code')).toHaveCount(0);
  }

  /** On an open keypad. The offer of a quicker way for the next time (passkey, fingerprint) is declined, unless `keep`. */
  async unlock(page: Page, pin = this.about.pin, keep = false) {
    for (const digit of pin) await page.getByRole('button', { name: digit, exact: true }).click();
    const button = page.getByRole('dialog').getByRole('button', { name: /^Unlock / });
    await button.click();
    await expect(button).toHaveCount(0);
    const later = page.getByRole('button', { name: 'Not now', exact: true });
    if (keep || !await later.isVisible()) return;
    await later.click();
    await expect(later).toHaveCount(0);
  }

  /** From now on this browser has a passkey: a virtual one of Chrome that says yes to everything. */
  async passkey(page: Page) {
    const cdp = await page.context().newCDPSession(page);
    await cdp.send('WebAuthn.enable');
    await cdp.send('WebAuthn.addVirtualAuthenticator', {
      options: { protocol: 'ctap2', transport: 'internal', hasResidentKey: true, hasUserVerification: true, isUserVerified: true, automaticPresenceSimulation: true },
    });
  }

  /** The clock of all PCs goes on. */
  clock(seconds: number) {
    const now = Number(readFileSync(this.about.clock, 'utf8'));
    writeFileSync(`${this.about.clock}.new`, String(now + seconds));          // whole or not at all: every second somebody reads it
    renameSync(`${this.about.clock}.new`, this.about.clock);
  }

  /** What the fake Bot API got. */
  sent() { return lines<{ method: string; text?: string; [key: string]: unknown }>(this.about.telegram); }

  /** What the bot asks a PC for. */
  chat<T = unknown>(pc: string, cmd: string, args: object = {}) { return this.tell<T>({ do: 'chat', pc, cmd, args }); }

  /** What `vpc` does at the PC, as root would. */
  admin<T = unknown>(pc: string, cmd: string, args: object = {}) { return this.tell<T>({ do: 'admin', pc, cmd, args }); }

  /** The commands that vpc-root of a PC would have run. */
  exec(pc: string) { return lines<{ argv: string[] }>(this.about.pcs[pc].exec_log).map(({ argv }) => argv); }

  /** The actions that the agent answered from a fixture. */
  acts(pc: string) { return lines<{ act: string; args: Record<string, unknown> }>(this.about.pcs[pc].acts_log); }

  /** Changes a fixture while the PC runs: `acts/<id>.json`, `topics/<name>.json`, `caps.json`, `exec.json`. Without data it is gone. */
  fixture(pc: string, name: string, data?: unknown) {
    const path = join(this.about.pcs[pc].fixtures, name);
    if (data === undefined) { rmSync(path, { force: true }); return; }
    mkdirSync(dirname(path), { recursive: true });
    writeFileSync(path, JSON.stringify(data));
  }

  off(pc: string) { return this.tell({ do: 'stop', pc }); }
  on(pc: string) { return this.tell({ do: 'start', pc }); }
  restartFront() { return this.tell({ do: 'front' }); }
  logs() { return this.tell<string>({ do: 'logs' }); }
}

export const test = base.extend<{ pcs: string[]; joined: boolean; spare: string[]; world: World }>({
  pcs: [['mercy', 'girni'], { option: true }],
  joined: [false, { option: true }],
  spare: [[], { option: true }],
  world: async ({ playwright, pcs, joined, spare }, use, info) => {
    const world = await World.start(pcs, playwright.chromium, { joined, spare });
    await use(world);
    if (info.status !== info.expectedStatus) writeFileSync(info.outputPath('stack.log'), await world.logs());
    await world.close();
  },
});
