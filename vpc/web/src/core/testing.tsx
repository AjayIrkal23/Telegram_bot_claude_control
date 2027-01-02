import { act as settle, fireEvent, render, screen, waitFor, type RenderResult } from '@testing-library/react';
import type { ReactElement } from 'react';
import { inject } from 'vitest';
import { ChangeBar } from './act/ChangeBar.tsx';
import { Watcher } from './act/Watcher.tsx';
import { HOLD_MS } from './kit/Button.tsx';
import { PcScope } from './kit/PcBadge.tsx';
import { Overlays, Toasts } from './shell/Overlays.tsx';
import { Shell } from './shell/Shell.tsx';
import { reachable, startApp } from './state/app.ts';
import { startNav } from './state/nav.ts';
import { FakeLink } from './testing/fakeLink.ts';
import { CAPS } from './testing/fixtures.ts';
import type { AreaDef } from './types/area.ts';
import type { Pc, PcName } from './types/pc.ts';
import type { ActionMeta, Level } from './types/registry.ts';
import type { System } from './types/system.ts';

declare module 'vitest' {
  export interface ProvidedContext { registry: { pcs: Pc[]; actions: Record<string, ActionMeta[]>; topics: Record<string, Level>; pages: string[]; desktop: string[] } }
}

export type RenderAreaOptions = {
  /** The PC of the screen; mercy, or girni for one that others use. */
  pc?: PcName;
  /** The system of that PC, and the pages that it serves (ids of `registry.PAGES`); without them Linux and all. */
  system?: System;
  pages?: string[];
  /** Put over those of that PC (testing/fixtures.ts): `{ wifi: false }` takes one away. */
  caps?: Record<string, boolean | string | string[]>;
  /** What a topic sends, by its name; an `Error` (VpcError) becomes the topic's error. A topic that is not named says nothing. */
  topics?: Record<string, unknown>;
  /** Answers every action; without an answer it is `true`. Throw a `VpcError` for a refusal. */
  act?: (id: string, args: any) => unknown;
  unlocked?: boolean;
  switches?: Record<string, unknown>;
  /** For `QuickGrid` and the search: the areas that the app has. */
  areas?: AreaDef[];
  /** PCs beside those of pcs.json, by their names; each has what the first one has. */
  more?: PcName[];
};

type Rendered = RenderResult & { link: FakeLink; links: Record<PcName, FakeLink> };

/**
 * Draws a part of an area as it stands in the app: with the real registry, so that questions, PIN sheets, the after text and
 * the change bar come as they will. `link` is the PC of the screen: `link.ran` holds every action that ran, `link.tell(topic,
 * data)` sends new data, `link.set({ changes })` changes its state. The other PC is there too, in `links`.
 */
export function renderArea(element: ReactElement, options: RenderAreaOptions = {}): Rendered {
  const { own, links } = startFake(options);
  const view = render(
    <>
      <PcScope pc={own}>{element}</PcScope>
      <ChangeBar />
      <Watcher />
      <Overlays />
      <Toasts />
    </>,
  );
  return { ...view, link: links[own.name], links };
}

/** The whole app, with its bars, opened at `path`: `[]` Home, `['mercy', 'files']` a tab. The page comes from `page`. Back works. */
export function renderApp(path: string[] = [], options: RenderAreaOptions & { page?: PcName } = {}): Rendered {
  const { own, links } = startFake(options);
  history.replaceState(null, '');      // else the page that the test before left there would be opened
  startNav(path);
  return { ...render(<Shell />), link: links[own.name], links };
}

function startFake(options: RenderAreaOptions & { page?: PcName }): { own: Pc; links: Record<PcName, FakeLink> } {
  const { pcs: all, actions, topics: levels } = inject('registry');
  const wanted = options.pc ?? all[0].name;
  const made: Pc[] = (options.more ?? []).map((name) => ({ name, host: `${name}.example.in`, shared: false, letter: name[0].toUpperCase(), shape: 'circle', place: '' }));
  const pcs = [...all, ...made].map((pc) => (pc.name === wanted && options.system ? { ...pc, system: options.system } : pc));
  const own = pcs.find((pc) => pc.name === wanted) ?? pcs[0];
  const config = { pc: options.page ?? pcs[0].name, build: 'test', bot: 'test_bot', caa: true, pcs };
  const links = Object.fromEntries(reachable(config).map((pc) => [pc.name, new FakeLink(pc, {
    actions: actions[pc.name] ?? actions[all[0].name], levels, caps: { ...(CAPS[pc.name] ?? CAPS[all[0].name]), ...(pc === own ? options.caps : {}) }, topics: options.topics, act: options.act,
    unlocked: options.unlocked, switches: options.switches, pages: pc === own ? options.pages : undefined,
  })]));
  startApp(config, Object.values(links), options.areas ?? []);
  return { own, links };
}

/** What an open question says, in one line: "Turn off Bluetooth on mercy? MX Keys stops working." Its rows are not in it. */
export async function askedText(): Promise<string> {
  const title = await waitFor(() => [...document.querySelectorAll('dialog[open]:not([data-closing]) h2')].find((one) => /\?$/.test(one.textContent!)) ?? Promise.reject(new Error('nothing was asked')));
  // The title keeps a name together with an invisible joiner after its hyphen; what is asked is the words.
  return [title, ...title.closest('dialog')!.querySelectorAll('p')].map((one) => one.textContent!.replaceAll('\u2060', '')).join(' ');
}

/** Taps the button that answers an open question: "Turn off Wi-Fi on mercy". */
export async function sayYes(): Promise<void> {
  const button = await waitFor(() => document.querySelector('dialog[open]:not([data-closing]) [data-answer]') ?? Promise.reject(new Error('nothing was asked')));
  await settle(async () => { fireEvent.click(button); });
}

/** Holds the button of an open hold sheet for as long as it wants to be held. */
export async function holdToConfirm(): Promise<void> {
  const button = await screen.findByRole('button', { name: /^Hold/ });
  fireEvent.pointerDown(button);
  await settle(() => new Promise((done) => { setTimeout(done, HOLD_MS + 60); }));
}

/** Types a PIN on the keypad and confirms it, as after a held button of a `D` action or for the unlock. */
export async function typePin(pin = '246813'): Promise<void> {
  // The button below the keys: it says the deed, and the page below the sheet may have an "Unlock mercy" too.
  const send = await waitFor(() => screen.getByRole('button', { name: '1' }).closest('dialog')?.querySelector('[data-kind="primary"]') ?? Promise.reject(new Error('no PIN is asked for')));
  for (const digit of pin) fireEvent.click(screen.getByRole('button', { name: digit }));
  await settle(async () => { fireEvent.click(send); });
}
