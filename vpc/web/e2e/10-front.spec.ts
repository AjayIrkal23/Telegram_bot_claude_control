// Scenario 10 (tests.md 2): the server's front starts anew and the app finds its PC again within 30 s; then mercy is off,
// and girni's own page opens: the device that was connected there unlocks with the PIN and opens a terminal.
import { expect, go, into, open, shown, test, type } from './work/pc.ts';

const PCS = ['mercy', 'girni'];
test.use({ pcs: PCS });

test('after a restart of the front the app is back, and with mercy off girni\'s own page still works', async ({ world }) => {
  const mercy = await into(world, 'mercy', 'desk');
  // Once, while mercy is there: girni's own page, with a key of its own.
  const own = await mercy.context().newPage();
  await world.open('girni', { in: own });
  await world.pairByCode(own, 'girni');

  await go(mercy, 'mercy', 'terminal');
  const id = await open(world, mercy, { title: 'mine' });
  await type(mercy, 'echo one-$((1+1))\n');
  await expect.poll(() => shown(world, id)).toContain('one-2');
  const sockets: string[] = [];
  mercy.on('websocket', (socket) => sockets.push(new URL(socket.url()).pathname));

  await world.restartFront();
  await expect.poll(() => sockets, { timeout: 30_000 }).toContain('/ws/rpc');
  await expect.poll(() => sockets, { timeout: 30_000 }).toContain('/ws/term');
  await type(mercy, 'echo two-$((2+1))\n');
  await expect.poll(() => shown(world, id)).toContain('two-3');
  await expect(mercy.getByText('mercy does not answer', { exact: false })).toHaveCount(0);

  await own.close();
  await world.off('mercy');
  await go(mercy);
  await expect(mercy.getByText('mercy does not answer', { exact: false }).first()).toBeVisible({ timeout: 30_000 });

  const girni = await mercy.context().newPage();
  await world.open('girni', { in: girni });
  await girni.getByRole('button', { name: 'Unlock girni', exact: true }).first().click();
  await world.unlock(girni);
  await go(girni, 'girni', 'terminal');
  const there = await open(world, girni, { pc: 'girni', title: 'here' });
  await type(girni, 'echo three-$((2+2))\n');
  await expect.poll(() => shown(world, there, { pc: 'girni' })).toContain('three-4');
});
