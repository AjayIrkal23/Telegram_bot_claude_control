/** The first PIN whose unlock fails, and "Lock everything" that reaches the page from somewhere else. */
import { beforeEach, expect, test, vi } from 'vitest';
import { utf8 } from '../lib/bytes.ts';
import { onForgetTyped } from '../pin/forget.ts';
import { fakeNet, paired } from '../testing/fakeNet.ts';

beforeEach(() => { vi.unstubAllGlobals(); });

test('an unlock that fails after the PIN was stored says so, and the PC counts as one with a PIN', async () => {
  const net = await fakeNet({ girni: { pin: null } });
  const link = await paired(net, 'girni', false);
  await link.connect();
  let stored: string | null = null;           // the PC keeps the PIN, and the unlock right after is turned down
  Object.defineProperty(net.pcs.girni, 'pin', { get: () => (stored === null ? null : '000000'), set: (pin: string) => { stored = pin; } });
  await expect(link.setPin(utf8('975310'))).rejects.toMatchObject({ extra: { pinStored: true } });
  expect(stored).toBe('975310');
  expect(link.get()).toMatchObject({ pinSet: true, unlocked: false });
});

test('a lock of everything by another device or the chat throws a waiting PIN away too, an idle lock does not', async () => {
  const net = await fakeNet();
  const link = await paired(net, 'mercy');
  await link.connect();
  const forget = vi.fn();
  const done = onForgetTyped(forget);
  net.pcs.mercy.send({ t: 'locked', reason: 'idle' });
  net.pcs.mercy.send({ t: 'locked', reason: 'lock_all' });
  await vi.waitFor(() => expect(forget).toHaveBeenCalledTimes(1));
  done();
});
