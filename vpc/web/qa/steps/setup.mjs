// How a person goes through the pages of the setup (vpc/install/page/look.mjs): the moves, and the way from the start to a
// page. `$name` is one of the made-up values of vpc/install/page/fake_pc.py, so no secret stands here.
export function moves(page, values, tell) {
  const real = (text) => text.replace(/^\$([a-z-]+)$/, (_, name) => values[name]);
  const button = (label) => page.getByRole('button', { name: label, exact: typeof label === 'string' }).filter({ visible: true });
  const m = {
    page, tell,
    now: () => page.locator('main').getAttribute('data-page'),
    on: (name) => page.waitForSelector(`main[data-page="${name}"]`),
    press: (label) => button(label).click(),
    next: () => page.locator('button[type="submit"]').click(),
    type: (label, text) => page.getByLabel(label, { exact: true }).fill(real(text)),
    pick: (label) => page.getByRole('radio', { name: label }).check(),
    tick: (label) => page.getByRole('checkbox', { name: label }).click(),
    says: (text) => page.locator('#result', { hasText: text }).waitFor(),
    sees: (text) => page.getByText(text).filter({ visible: true }).first().waitFor(),
    has: (label) => button(label).first().waitFor(),
    menu: (label) => page.locator('.menu button', { hasText: new RegExp(`^${label}`) }).click(),
  };
  return m;
}

const LINE = 'Public address, or the line of your server';
const TOKEN = 'Token of the bot';
const PIN = ['PIN, 6 to 32 characters', 'PIN again'];
export const LABELS = { LINE, TOKEN, PIN };

// What he answers on each page when nothing else is said; `said` has other answers by the name of the page.
const ANSWERS = {
  start: (m) => m.press('Start'),
  invite: (m, text) => text && m.type('Invitation', text),
  name: (m, text) => m.type('Name', text ?? 'studio'),
  shared: (m, label) => label && m.pick(label),
  from_shared: (m, label) => label && m.pick(label),
  server: async (m, text) => {
    if (text !== null && await m.page.getByLabel(LINE, { exact: true }).isVisible()) await m.type(LINE, text ?? '$line-ok');
    if (text === null) for (let press = 0; press < 2; press += 1) await m.press('Go on without an address');   // the box, then in it
  },
  bot: async (m, given) => {
    if (given instanceof RegExp) await m.pick(given);
    const box = m.page.getByLabel(TOKEN, { exact: true });
    if (typeof given === 'string' || await box.isVisible()) await box.waitFor().then(() => m.type(TOKEN, given ?? '$token-good'));
  },
  owner: async (m, label) => {
    if (label || await m.page.getByRole('radio').count()) return m.pick(label ?? /^Yes/);
    await m.page.locator('svg.qr').waitFor();
    await m.tell('do tap');
    return m.says('is the owner');
  },
  folders: () => undefined,
  pin: async (m, text) => {
    if (text === null) return m.press('Set it later on the phone');
    if (await m.page.getByLabel(PIN[0], { exact: true }).count()) for (const one of PIN) await m.type(one, text ?? '$pin');
    return undefined;
  },
  login: async (m, how) => {
    if (!how) return;
    await m.pick(how);
    if (!/now/.test(how.source)) return;
    await m.type('Name', 'ajay');
    await m.type('Password, at least 12 characters', '$password');
    await m.type('Password again', '$password');
  },
};

/** From where he stands to the page `goal`, with Next at each page between; a note that has to be read is passed. */
export async function to(m, goal, said = {}) {
  for (let step = 0; step < 14; step += 1) {
    const now = await m.now();
    if (now === goal) return;
    if (now === 'summary') {
      if (goal !== 'run' && goal !== 'end') return;
      await m.press(/^(Install|Update|Update anyway)$/);
      await m.page.waitForFunction(() => document.querySelector('main').dataset.page !== 'summary');
      continue;
    }
    await ANSWERS[now](m, said[now]);
    const gone = () => m.page.waitForFunction((was) => document.querySelector('main').dataset.page !== was, now, { timeout: 1500 })
      .then(() => true, () => false);
    for (let press = 0; press < 3 && await m.now() === now; press += 1) {
      // In one go with the look at the page: on a slow PC the next page would come in between and get this Next.
      await m.page.evaluate((was) => document.querySelector('main').dataset.page === was
        && document.querySelector('button[type="submit"]')?.click(), now);
      if (await gone()) break;
    }
    if (await m.now() === now) throw new Error(`${now} does not go on: ${await m.page.locator('main').innerText()}`);
  }
}
