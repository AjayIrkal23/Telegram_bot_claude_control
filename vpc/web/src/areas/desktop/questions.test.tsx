/** What he is asked names the thing as he knows it. */
import { act, fireEvent, screen } from '@testing-library/react';
import { expect, it } from 'vitest';
import { VpcError } from '../../core/index.ts';
import { askedText, holdToConfirm, renderArea } from '../../core/testing.tsx';
import { AppsPage } from './AppsPage.tsx';
import { answers, APPS, WINDOWS } from './fixtures.ts';
import { WindowsPage } from './WindowsPage.tsx';

const press = async (role: 'button' | 'switch', name: string | RegExp) => {
  const found = await screen.findByRole(role, { name });
  await act(async () => { fireEvent.click(found); });
};

it('names the window when force quitting it needs the question about a protected program', async () => {
  const icons = answers({ 'apps.icons': {} });
  renderArea(<WindowsPage />, {
    topics: { windows: WINDOWS },
    act: (id, args) => {
      if (id !== 'windows.force_quit') return icons(id, args);
      throw new VpcError('need_danger', 'It is protected.', { act: 'proc.protected', args: { pid: 1, start: 1, signal: 'KILL' }, why: 'It runs the desktop.' });
    },
  });
  await press('button', /Draft/);
  await press('button', 'Force quit');
  await holdToConfirm();
  expect(await askedText()).toContain('End <img src=x onerror=alert(1)> Draft on mercy? It runs the desktop.');
});

it('names a permission in words when it asks about changing it', async () => {
  renderArea(<AppsPage />, { act: answers({ 'apps.icons': {}, 'apps.permissions': { portal: [{ app: 'snap.firefox', table: 'background', id: 'background', allow: true }], snap: [] } }), topics: { apps: APPS } });
  await press('button', /^Firefox/);
  await press('switch', 'Run in the background');
  expect(await askedText()).toContain('Turn off the permission Run in the background of Firefox on mercy?');
});
