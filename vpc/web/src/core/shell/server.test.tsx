/**
 * A server: no desktop, no NetworkManager, no sound card, no print service. Every page of the app, with every area, opens,
 * is absent or says what is missing, and none stops because of a fault (U38).
 */
import { act, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, inject, test, vi } from 'vitest';
import { loadAreas } from '../loadAreas.ts';
import { VpcError } from '../net/error.ts';
import { replace } from '../state/nav.ts';
import { renderApp } from '../testing.tsx';
import { acts, topics } from '../testing/fixtures.ts';

// jsdom has no canvas: the charts draw nothing here.
vi.mock('uplot', () => ({ default: class { over = { getBoundingClientRect: () => ({ left: 0, top: 0 }) }; setData() {} setSize() {} setCursor() {} destroy() {} } }));

const SERVER = {
  desktop: false, gnome: false, nm: false, wifi: false, bluetooth: false, sound_out: false, camera: false, printing: false, x11: false,
  mutter: false, extension: false, face_guard: false, warp: false, rtc: false, talk: false, wake: false,
};
const BROKEN = /stopped because of a fault|could not be loaded/;
const refused = () => new VpcError('not_supported', 'mercy does not have this.');
const areas = loadAreas();
const TABS = new Set(['overview', 'screen', 'terminal', 'files']);

/** Every address that leads to a page: the four tabs, their own pages inside, and every page of Settings. */
const paths = () => [
  ...inject('registry').pages.map((id) => (TABS.has(id) ? [id] : ['settings', id])),
  ...areas.filter((area) => TABS.has(area.tab) && area.id !== area.tab).map((area) => [area.tab, area.id]),
  ['overview', 'cpu'], ['overview', 'gpu'], ['overview', 'disks'], ['files', 'transfers'], ['settings'],
];

/** As the agent does: without a desktop it serves none of its pages (handshake.py). */
const served = () => inject('registry').pages.filter((id) => !inject('registry').desktop.includes(id));

/** A server's figures, and nothing for what it does not have; or a PC that refuses everything. */
const answers = {
  'what a server says': {
    ...topics(false), bt: { present: false, devices: [] }, apps: { rows: [] }, containers: { rows: [] },
    identity: { os: 'Ubuntu Server', kernel: '', cpu: '', threads: 8, ram_total: 32e9, gpus: [], boot_at: 0, reboot_required: [] },
  },
  'every part refused': Object.fromEntries(Object.keys(inject('registry').topics).map((name) => [name, refused()])),
};

let said: unknown[][] = [];
beforeEach(() => { said = []; vi.spyOn(console, 'error').mockImplementation((...args) => { said.push(args); }); });
afterEach(() => { replace([]); vi.restoreAllMocks(); });

// The pages that are fetched late, before the first look for them.
const LATE = () => Promise.all([import('../../areas/files/FilesPage.tsx'), import('../../areas/code/CodePage.tsx'), import('../../areas/terminal/TerminalPage.tsx')]);

test.each(Object.keys(answers) as (keyof typeof answers)[])('every page of a server opens and none breaks: %s', async (kind) => {
  await LATE();
  const broken: string[] = [];
  for (const path of paths()) {
    said = [];
    const view = renderApp(['mercy', ...path], {
      areas, caps: SERVER, pages: served(), topics: answers[kind],
      act: (id) => { if (kind === 'what a server says' && id in acts) return acts[id]; throw refused(); },
    });
    await act(() => new Promise((done) => setTimeout(done, 20)));
    if (BROKEN.test(view.container.textContent!)) broken.push(`${path.join('/')}: ${String(said[0]?.[0]).slice(0, 200)}`);
    if (!view.container.textContent) broken.push(`${path.join('/')}: an empty window`);
    view.unmount();
  }
  expect(broken).toEqual([]);
}, 60_000);

test('a page of the desktop says that this PC has none', async () => {
  for (const path of [['screen'], ['settings', 'appearance'], ['settings', 'windows']]) {
    const view = renderApp(['mercy', ...path], { areas, caps: SERVER, pages: served() });
    expect(screen.getByText('mercy has no desktop.')).toBeTruthy();
    view.unmount();
  }
});
