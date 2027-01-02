import { act, renderHook } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { keep as keepEditor, readKept as readEditor } from '../../areas/code/lib/kept.ts';
import { useLook } from '../../areas/files/hooks/useFiles.ts';
import { recent, remember } from '../../areas/files/transfers/lib/recent.ts';
import { noteUnsent } from '../../areas/files/transfers/queue/lost.ts';
import type { Batch, Item } from '../../areas/files/transfers/types.ts';
import { useKept } from '../../areas/screen/kept.ts';
import { keepDesk, readDesk } from '../../areas/terminal/desk/desk.ts';
import { useFont } from '../../areas/terminal/lib/kept.ts';
import { PcScope } from '../kit/PcBadge.tsx';
import { followKeeping } from '../start.tsx';
import { fakeNet } from '../testing/fakeNet.ts';
import { startApp } from './app.ts';
import { keepAsUsual } from './keep.ts';

const PASSWORD = 'correct horse battery staple';

afterEach(() => { keepAsUsual(); vi.unstubAllGlobals(); });

test('a browser signed in "Only for today" uses every part that remembers, and nothing of it reaches the browser', async () => {
  const net = await fakeNet({ mercy: { web: { user: 'ajay', password: PASSWORD } } }, 'web');
  const mercy = net.link('mercy');
  startApp({ pc: 'mercy', build: '1', bot: '', caa: true, pcs: [mercy.pc] }, [mercy], []);
  followKeeping([mercy]);
  await mercy.signIn('ajay', PASSWORD, false);
  await vi.waitFor(() => expect(mercy.get().ready).toBeTruthy());

  keepEditor('mercy', { ...readEditor('mercy'), files: [{ path: '/home/ajay/secret.txt', line: 3 }] });
  keepDesk('mercy', { ...readDesk('mercy'), active: 't1' });
  remember('mercy', { path: '/home/ajay/Documents' });
  noteUnsent(() => ({
    batches: [{ id: 1, pc: 'mercy', dir: { path: '/home/ajay' }, root: false, state: 'open', note: '', left: [] } as Batch],
    items: [{ id: 1, batch: 1, pc: 'mercy', dir: { path: '/home/ajay' }, name: 'taxes.pdf' } as Item], copies: [],
  }), { item: () => true, copy: () => true });
  window.dispatchEvent(new Event('pagehide'));
  const wrapper = ({ children }: { children: React.ReactNode }) => <PcScope pc={mercy.pc}>{children}</PcScope>;
  const hooks = renderHook(() => ({ screen: useKept('mercy'), files: useLook(), font: useFont(false) }), { wrapper });
  act(() => {
    hooks.result.current.screen[1]({ mode: 'touch' });
    hooks.result.current.files[1]({ hidden: true });
    hooks.result.current.font[1](18);
  });

  expect(Object.keys(localStorage)).toEqual([]);
  // and while the page is open it works as anywhere
  expect([readEditor('mercy').files[0].path, readDesk('mercy').active, recent().pc]).toEqual(['/home/ajay/secret.txt', 't1', 'mercy']);
  expect([hooks.result.current.screen[0].mode, hooks.result.current.files[0].hidden, hooks.result.current.font[0]]).toEqual(['touch', true, 18]);
});
