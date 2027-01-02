// Scenario 16 (tests.md 2): the app of its own. Installable under its own name; a PC that is off; a new build; a PC that
// speaks another version; a page whose script does not come.
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { paired } from './app/steps.ts';
import { expect, go, into, open, reload, test, unlockAgain, type World } from './work/pc.ts';

test.use({ pcs: ['mercy', 'girni'] });

test('Chrome would install the page of either PC, each under its own name', async ({ world }) => {
  const names: string[] = [];
  for (const pc of ['mercy', 'girni']) {
    const page = await world.open(pc);
    await world.pairByCode(page, pc);                                     // the worker comes with the first connection
    await page.evaluate(() => navigator.serviceWorker.ready);
    const cdp = await page.context().newCDPSession(page);
    const { installabilityErrors } = await cdp.send('Page.getInstallabilityErrors');
    // A browser of the test is a private one; that says nothing of the page.
    expect(installabilityErrors.filter(({ errorId }) => errorId !== 'in-incognito')).toEqual([]);
    const { data, errors } = await cdp.send('Page.getAppManifest');
    expect(errors).toEqual([]);
    names.push((JSON.parse(data!) as { name: string }).name);
  }
  expect(names).toEqual(['Docketrun Assist', 'Docketrun Assist girni']);
});

test('a PC that is off: the offline page within 10 s with the way to girni, which goes on by itself to the page that was asked for', async ({ world }) => {
  const page = await into(world);
  await expect.poll(() => page.evaluate(async () => Boolean(await caches.match('/offline/silent')))).toBe(true);
  await world.off('mercy');
  const began = Date.now();
  await page.goto(world.url('mercy', '/?pc=mercy&view=activity'));
  await expect(page.getByText('mercy does not answer')).toBeVisible({ timeout: 10_000 });
  expect(Date.now() - began).toBeLessThan(10_000);
  await expect(page.getByRole('link', { name: "Open girni's page" })).toHaveAttribute('href', world.url('girni'));
  await world.on('mercy');
  await expect(page.getByRole('heading', { name: 'Activity' })).toBeVisible({ timeout: 40_000 });
});

/** As after an update of the PC, for the page that is open: another build in its `config.json`, and what is new. */
function publish(world: World, build: string, news: { build: string; what: string[] }[]) {
  const path = join(world.about.pcs.mercy.dir, 'web/config.json');
  writeFileSync(path, JSON.stringify({ ...JSON.parse(readFileSync(path, 'utf8')) as object, build, changes: news }));
}

test('a new build: with a terminal open a line only, then the dialog with what is newer; nothing loads anew by itself, Later is silent for 4 hours', async ({ world }) => {
  const own = (JSON.parse(readFileSync(join(import.meta.dirname, '../../changes.json'), 'utf8')) as { build: string }[])[0].build;
  const page = await into(world);
  await page.clock.install();
  await reload(page);
  await go(page, 'mercy', 'terminal');
  await open(world, page);
  await page.evaluate(() => { (window as { mark?: string }).mark = 'still here'; });
  publish(world, '2099-01-02.1', [
    { build: '2099-01-02.1', what: ['A newer one.'] }, { build: own, what: ['What runs here already.'] }, { build: '2000-01-01.1', what: ['An old one.'] },
  ]);
  await page.clock.fastForward('10:01');                                      // the look of every ten minutes
  const line = page.getByText('New version, when you are finished here');
  const dialog = page.getByRole('dialog', { name: 'New version of Docketrun Assist' });
  await expect(line).toBeVisible();
  await expect(dialog).toHaveCount(0);

  await go(page, 'mercy', 'overview');
  await expect(dialog.getByRole('listitem')).toHaveText(['A newer one.']);
  await dialog.getByRole('button', { name: 'Later', exact: true }).click();
  await expect(dialog).toHaveCount(0);
  await page.clock.fastForward('03:59:00');
  await expect(dialog).toHaveCount(0);
  await page.clock.fastForward('02:00');
  await expect(dialog).toBeVisible();
  expect(await page.evaluate(() => (window as { mark?: string }).mark)).toBe('still here');

  // The page comes again, the same one and still unlocked. The files did not change here, so it says the version did not arrive.
  await dialog.getByRole('button', { name: 'Update now', exact: true }).click();
  await expect(page.getByText('The new version did not arrive. Try again later.')).toBeVisible();
  expect(await page.evaluate(() => [(window as { mark?: string }).mark, (history.state as { path: string[] }).path])).toEqual([undefined, ['mercy', 'overview']]);
  await expect(page.getByRole('button', { name: 'Unlock mercy', exact: true })).toHaveCount(0);

  // The PC itself was updated: its services start anew, and the page asks for the PIN once more.
  await world.off('mercy');
  await world.on('mercy');
  await unlockAgain(world, page);
});

test('a PC that speaks a newer version: its card says so and offers its own page, and nothing is sent to it', async ({ world }) => {
  const page = await world.open('mercy', { size: 'desk' });
  let newer = false;
  const sent: string[] = [];
  await page.routeWebSocket(`wss://${world.about.pcs.girni.host}/ws/rpc`, (mine) => {
    const pc = mine.connectToServer();
    mine.onMessage((message) => { if (newer) sent.push(String(message)); pc.send(message); });
    pc.onMessage((message) => {
      const frame = JSON.parse(String(message)) as { t: string };
      mine.send(newer && frame.t === 'hello' ? JSON.stringify({ ...frame, v: 2 }) : message);
    });
  });
  await page.reload();
  await paired(world, page, 'mercy', ['girni']);
  newer = true;
  await page.reload();
  await expect(page.getByText('girni and this page do not fit: one of the two is not updated. Update it: Your PCs, girni, Download the installer.')).toBeVisible();
  await expect(page.getByRole('button', { name: "Open girni's page", exact: true })).toBeVisible();
  await page.waitForTimeout(1500);
  expect(sent).toEqual([]);
});

test('a page whose script does not come shows its plain text after 10 s', async ({ world }) => {
  const page = await world.open('mercy', { size: 'desk' });
  await page.route(/\.js($|\?)/, (route) => route.abort());
  const began = Date.now();
  await page.reload();
  await expect(page.getByText('This page does not start.')).toBeVisible({ timeout: 15_000 });
  expect(Date.now() - began).toBeGreaterThan(9_000);
});
