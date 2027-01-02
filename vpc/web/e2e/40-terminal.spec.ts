// Scenario 4 (tests.md 2): a terminal as yourself shows what the shell says and is still there after a reload; one as
// root needs the unlock and his yes for that one step, and carries its mark.
import { confirm, expect, folderOf, go, into, open, reload, shown, terminals, test, type } from './work/pc.ts';

test('a terminal stays over a reload, and one as root asks first and is marked', async ({ world }) => {
  const page = await into(world);
  await go(page, 'mercy', 'terminal');
  const id = await open(world, page, { title: 'mine' });
  await type(page, 'echo vpc-$((6*7))\n');
  await expect.poll(() => shown(world, id)).toContain('vpc-42');

  // The page shows it too, not only the shell.
  await page.getByRole('button', { name: 'History', exact: true }).click();
  await expect(page.getByRole('log')).toContainText('vpc-42');
  await page.getByRole('button', { name: 'Back to the terminal', exact: true }).click();

  await reload(page);
  await go(page, 'mercy', 'terminal', id);
  await page.getByRole('button', { name: 'History', exact: true }).click();
  await expect(page.getByRole('log')).toContainText('vpc-42');
  expect(terminals(world)).toEqual([id]);

  await page.getByRole('button', { name: 'Back to the terminal', exact: true }).click();
  await go(page, 'mercy', 'terminal');
  await page.getByRole('button', { name: 'New terminal', exact: true }).first().click();
  const sheet = page.getByRole('dialog', { name: /^New terminal/ });
  await sheet.getByRole('tab', { name: 'As root' }).click();
  await sheet.getByLabel('Folder').fill(folderOf(world));          // in the test mode root cannot enter /root
  await sheet.getByRole('button', { name: /^Open( in .*)?$/ }).click();
  await expect(page.getByRole('dialog').filter({ hasText: 'It can do anything there.' })).toBeVisible();
  expect(terminals(world, { root: true })).toEqual([]);          // nothing opens before his yes
  await confirm(world, page, () => terminals(world, { root: true }).length === 1);
  await expect(page.getByRole('tab', { name: /root/i }).first()).toBeVisible();
});
