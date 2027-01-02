// Scenario 9 (tests.md 2): Lock everything ends the screen and the terminal views of both PCs, and every page that had one
// asks for the unlock. What runs in the terminals goes on.
import { readdirSync, readFileSync } from 'node:fs';
import type { Page } from '@playwright/test';
import { yes } from './pc/ask.ts';
import { drawn, picture } from './pc/screen.ts';
import { expect, go, into, open, terminals, test, tmux, type, type World } from './work/pc.ts';

const PCS = ['mercy', 'girni'];
test.use({ pcs: PCS });

/** The programs that make the picture of a PC's screen: those whose log is that PC's. */
const pictures = (world: World, pc: string) => readdirSync('/proc').filter((pid) => {
  try {
    return readFileSync(`/proc/${pid}/cmdline`, 'utf8').includes('fake_screen.py')
      && readFileSync(`/proc/${pid}/environ`, 'utf8').split('\0').includes(`VPC_FAKE_SCREEN=${world.about.pcs[pc].screen_log}`);
  } catch {
    return false;                                 // not a process, not ours, or gone meanwhile
  }
});

/** One more window of the same browser: its keys, its unlock. */
async function window_(world: World, of: Page) {
  const page = await of.context().newPage();
  await world.open('mercy', { in: page });
  return page;
}

test('Lock everything ends every screen and terminal view of both PCs', async ({ world }) => {
  const first = await into(world);
  await first.getByRole('button', { name: 'Connect girni', exact: true }).click();
  await world.pairByCode(first, 'girni');
  await first.getByRole('button', { name: 'Unlock girni', exact: true }).first().click();
  await world.unlock(first);

  const views: { pc: string; screen: Page; shell: Page; id: string }[] = [];
  for (const pc of PCS) {
    const screen = await window_(world, first);
    await go(screen, pc, 'screen');
    await drawn(screen, pc);
    const shell = await window_(world, first);
    await go(shell, pc, 'terminal');
    const id = await open(world, shell, { pc, title: 'mine' });
    await type(shell, 'echo ready-$((40+2))\n');
    await expect.poll(() => tmux(world, ['capture-pane', '-p', '-t', `=${id}:`], { pc })).toContain('ready-42');
    await expect.poll(() => tmux(world, ['list-clients'], { pc })).not.toBe('');
    views.push({ pc, screen, shell, id });
    expect(pictures(world, pc)).toHaveLength(1);
  }

  await first.getByRole('button', { name: 'Lock everything', exact: true }).first().click();
  await yes(first, /Lock everything/);
  await expect(first.getByText('Locked: mercy and girni')).toBeVisible();

  for (const { pc, screen, shell, id } of views) {
    await expect.poll(() => pictures(world, pc)).toEqual([]);                            // the picture's program is over
    await expect.poll(() => tmux(world, ['list-clients'], { pc })).toBe('');             // nothing is attached
    expect(terminals(world, { pc })).toEqual([id]);                                       // what runs there goes on
    for (const page of [screen, shell]) {
      await expect(page.getByRole('dialog', { name: `Unlock ${pc}` })
        .or(page.getByRole('button', { name: `Unlock ${pc}`, exact: true })).first()).toBeVisible();
    }
    await expect(picture(screen, pc)).toHaveCount(0);
  }
});
