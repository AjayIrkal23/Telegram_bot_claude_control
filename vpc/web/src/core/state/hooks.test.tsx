import { render, screen } from '@testing-library/react';
import { act, useLayoutEffect } from 'react';
import { expect, inject, test } from 'vitest';
import { FakeLink } from '../testing/fakeLink.ts';
import { startApp } from './app.ts';
import { useAllStates } from './hooks.ts';

function open(): FakeLink {
  const { pcs } = inject('registry');
  const links = pcs.map((pc) => new FakeLink(pc, {}));
  startApp({ pc: pcs[0].name, build: 'test', bot: '', caa: true, pcs }, links, []);
  return links[0];
}

test('a PC that answers while the page is being drawn for the first time is not shown as connecting', () => {
  const link = open();
  link.set({ state: 'connecting' });
  // Between the drawing and its effects: there a socket may bring the login.
  const Early = () => { useLayoutEffect(() => { link.set({ state: 'ready' }); }, []); return null; };
  const Page = () => <><p>{useAllStates().get(link.pc.name)!.state}</p><Early /></>;
  render(<Page />);
  expect(screen.getByText('ready')).toBeTruthy();
});

test('what changes on any PC is drawn once, and nothing without a change', () => {
  const link = open();
  let drawn = 0;
  const Page = () => { drawn += 1; return <p>{useAllStates().get(link.pc.name)!.rtt ?? 'none'}</p>; };
  const view = render(<Page />);
  act(() => { link.set({ rtt: 38 }); });
  expect(screen.getByText('38')).toBeTruthy();
  expect(drawn).toBe(2);
  view.unmount();
  link.set({ rtt: 40 });
  expect(drawn).toBe(2);
});
