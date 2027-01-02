"""The rows of the page around its areas (ui-shell.md 10): search, Home, the other PC, installing it, a new version, and
a network or a PC that does not answer."""
from vpc.tests.data.transfer.onmachine import fresh, python
from vpc.tests.machines.case import sh
from vpc.tests.machines.cases.browser import row, terminals
from vpc.tests.machines.cases.join import SECOND, once

NEWER = r"""
import json, sys
path = '/etc/vpc/page.json'                              # what an installed PC tells its pages (install/steps/page.py)
kept = open(path).read()
open(sys.argv[1], 'w').write(kept)
data = json.loads(kept)
data['build'] = '2099-01-01.1'
data['changes'] = [{'build': data['build'], 'what': ['A line of the test about what is new.']}, *data.get('changes', [])]
open(path, 'w').write(json.dumps(data))
"""
OLDER = r"""
import json, os
if os.path.exists('/var/tmp/vpc-page.json'):
    open('/etc/vpc/page.json', 'w').write(open('/var/tmp/vpc-page.json').read())
    os.remove('/var/tmp/vpc-page.json')
"""

SEARCH = r"""
await open([job.pc, 'overview']);
const find = async (words, label, path) => {
  await press(button('Search everything').first());
  const box = page.getByRole('dialog', { name: 'Search' });
  await box.getByRole('searchbox').fill(words);
  const hit = box.getByRole('region', { name: 'Results' }).getByText(label, { exact: true }).first();
  await hit.waitFor();
  await shot(`what "${words}" finds`);
  await press(hit);
  await box.waitFor({ state: 'hidden' });
  const now = await page.evaluate(() => history.state.path.join('/'));
  if (now !== `${job.pc}/${path}`) throw new Error(`"${words}" led to ${now}`);
};
await find('termi', 'Terminal', 'terminal');
await find('claude', 'Claude', 'settings/claude');
await shot('the page that was found');
"""

HOME = r"""
await open([]);
const main = page.locator('main');
const at = () => page.evaluate(() => history.state.path.join('/'));
await main.getByRole('button', { name: /homecheck/ }).first().waitFor();
await shot('the card of the PC and what runs on it');
await press(main.getByRole('button', { name: /homecheck/ }).first());
await page.getByRole('application', { name: `homecheck on ${job.pc}` }).waitFor();
if (!(await at()).startsWith(`${job.pc}/terminal`)) throw new Error(`the terminal of Home led to ${await at()}`);
await go([]);
await press(main.getByText(job.pc, { exact: true }).first());
await page.waitForTimeout(800);
if ((await at()) !== `${job.pc}/overview`) throw new Error(`the card led to ${await at()}`);
"""

SWITCH = r"""
const at = () => page.evaluate(() => history.state.path.join('/'));
await open([job.pc, 'terminal']);
// the head of a phone's page has "Switch to <PC>", the top line of a computer the names of the PCs
const to = (name) => (finger ? button(`Switch to ${name}`).first()
  : page.getByRole('navigation', { name: 'Your PCs' }).getByRole('button', { name, exact: true }));
// a newly paired PC asks for its PIN: not now
const later = async () => { await page.waitForTimeout(1500); if (await page.getByRole('dialog').first().isVisible()) await page.keyboard.press('Escape'); };
// this browser does not know the second PC yet: it is paired first, at its tab on a phone, on a page of its own on a computer
await press(to(job.args.second));
await page.waitForTimeout(1500);
const code = page.getByRole('textbox', { name: 'Pairing code' });
if (await code.isVisible()) {
  await code.fill(await ask('second_code'));
  await press(button('Connect'));
  await code.waitFor({ state: 'hidden', timeout: 20000 });
}
await later();
await go([job.pc, 'terminal']);
await press(to(job.args.second));
if ((await at()) !== `${job.args.second}/terminal`) throw new Error(`switching led to ${await at()}`);
await shot('the same tab of the other PC');
await later();
await press(to(job.pc));
if ((await at()) !== `${job.pc}/terminal`) throw new Error(`back led to ${await at()}`);
await button('New terminal').first().waitFor();
await shot('and back');
"""

INSTALL = r"""
await open([job.pc, 'settings', 'app']);
const cdp = await context.newCDPSession(page);
const { errors, url } = await cdp.send('Page.getAppManifest');
const { installabilityErrors } = await cdp.send('Page.getInstallabilityErrors');
if (!url || errors.length || installabilityErrors.length) throw new Error(`Chrome would not install it: ${JSON.stringify({ url, errors, installabilityErrors })}`);
await page.getByText('Install as an app').first().scrollIntoViewIfNeeded();
await shot('how this browser installs the app');
"""

UPDATE = r"""
await open([job.pc, 'overview']);
await ask('newer');
await page.reload();                                   // no unlock(): its Enter would press Later in the dialog
const told = await page.evaluate(() => fetch('/config.json', { cache: 'no-store' }).then((answer) => answer.json()).then((config) => config.build));
if (told !== '2099-01-01.1') throw new Error(`the PC still tells its pages build ${told}`);
const dialog = page.getByRole('dialog', { name: /^New version of/ });
await dialog.waitFor({ timeout: 30000 });
await dialog.getByText('A line of the test about what is new.').waitFor();
await shot('a new version: he is asked, nothing loads by itself');
await press(button('Later'));
await dialog.waitFor({ state: 'hidden' });
await go([job.pc, 'settings', 'app']);
await press(button('Update now').first());
await page.getByText('The new version did not arrive. Try again later.').waitFor({ timeout: 30000 });
await shot('loaded anew at his tap; the old page came, and it says so');
"""

OFFLINE = r"""
await open([job.pc, 'overview']);
await page.evaluate(() => navigator.serviceWorker.ready.then(() => true));
await page.reload(); await page.waitForTimeout(3000);
await context.setOffline(true);
await page.reload().catch(() => {});
await page.getByText('This device has no network').first().waitFor({ timeout: 20000 });
await shot('no network on the device');
await context.setOffline(false);
await ask('silent');
await page.reload().catch(() => {});
await page.getByText(`${job.pc} does not answer`).first().waitFor({ timeout: 40000 });
await shot('the PC does not answer');
await ask('back');
await page.getByText(`${job.pc} does not answer`).first().waitFor({ state: 'hidden', timeout: 90000 });
await page.getByText(job.pc).first().waitFor({ timeout: 30000 });
await shot('it answers again');
// what the browser itself says of a device without a network is no fault of the page
said.splice(0, said.length, ...said.filter((line) => !line.includes('ERR_INTERNET_DISCONNECTED')));
"""


async def _plain(world, size):
    await fresh(world)
    return {}, {}


async def _home(world, size):
    return await terminals(world, "homecheck")


async def _second(world, size):
    from vpc.tests.machines.bench import pair_code
    await once(world)                                  # the second PC gets the release and joins with an invitation
    await fresh(world)
    peers = (await world.d.topic("pcs"))["peers"]
    other = next(one for one in peers if one["name"] == SECOND)
    return {"second": SECOND, "hosts": [other["host"]]}, {"second_code": lambda: pair_code(world.m2)}


async def _update(world, size):
    await fresh(world)

    async def newer():
        await python(world, NEWER, "/var/tmp/vpc-page.json", user="root")
    return {}, {"newer": newer}


async def _older(world, *_):
    await python(world, OLDER, user="root")


async def _offline(world, size):
    await fresh(world)

    async def silent():                                # it holds its links and says nothing, as a PC that hangs does
        await sh(world.m, "kill -STOP $(pgrep -x vpc-door)")
    return {}, {"silent": silent, "back": lambda: _awake(world)}


async def _awake(world, *_):
    await sh(world.m, "kill -CONT $(pgrep -x vpc-door)")


CASES = {
    "page.search": row(SEARCH, _plain),
    "page.home": row(HOME, _home),
    "page.switch": row(SWITCH, _second, needs="two", seconds=500),
    "page.install": row(INSTALL, _plain),
    "page.update": row(UPDATE, _update, _older, undo=_older),
    "page.offline": row(OFFLINE, _offline, undo=_awake, breaks=True),
}
