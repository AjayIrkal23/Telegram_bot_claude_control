import { useEffect, useMemo, useState } from 'react';
import { absent } from '../act/texts.ts';
import { CORE_PAGES } from '../pages/SettingsList.tsx';
import { GROUPS, tabsOf } from '../shell/tabs.tsx';
import { getAreas, getLinks } from '../state/app.ts';
import { useAllStates, useTopicState } from '../state/hooks.ts';
import { serves } from '../system.ts';
import type { LinkState } from '../types/link.ts';
import type { Pc } from '../types/pc.ts';
import type { SettingIndexEntry } from '../types/registry.ts';
import type { Item } from './rank.ts';

/** Actions that belong to a thing on their page, or to the app itself (alone they mean nothing), and the logins that their area names itself.
 *  `vpc.login`: no page has the web login yet; whoever builds it takes that out. `talk.open`: its panel is Sound, and "Talk" leads to its own page. */
const INNER = /^(change|job|settings|files|rfiles|code|term|bt\.answer|claude\.login|github\.|vpc\.login|vpc\.prefs|vpc\.audit|power\.impact|apps\.icons|pkg\.simulate|speed\.history|net\.history|screen\.open|talk\.open)/;

type Place = { path: string[]; trail: string; needs?: string[] };

/** The pages of the core that the search finds. "Your PCs" is opened from This app and Home, not from the list of Settings. */
const SEARCHED = [...CORE_PAGES, { id: 'pcs', title: 'Your PCs', words: 'computers add another pair invitation bot token remove' }];

/** Where a page of this PC stands, for every `panel` of the registry and of a settings row. */
function places(pc: Pc, state?: LinkState): Map<string, Place> {
  const found = new Map<string, Place>(tabsOf(pc, state).map(({ id, title }) => [id, { path: [pc.name, id], trail: title }]));
  for (const area of getAreas()) {
    if (area.tab !== 'settings' || !serves(state, area.id)) continue;
    const group = GROUPS.find(({ id }) => id === area.group)?.title;
    found.set(area.id, { path: [pc.name, 'settings', area.id], trail: ['Settings', group, area.title].filter(Boolean).join(' › '), needs: area.needs });
  }
  // The list of the PCs belongs to the app: it is found whatever pages this PC names, as it opens (shell/PcPage.tsx).
  for (const { id, title } of SEARCHED) if (id === 'pcs' || serves(state, id)) found.set(id, { path: [pc.name, 'settings', id], trail: `Settings › ${title}` });
  return found;
}

function fixed(pc: Pc, state: LinkState, rows: SettingIndexEntry[]): Item[] {
  const where = places(pc, state);
  const why = (needs?: string[]) => (state.ready ? absent(needs, state.caps, pc) : null);
  const page = (id: string) => where.get(id);
  const items: Item[] = [];
  for (const area of getAreas()) {
    if (!page(area.tab === 'settings' ? area.id : area.tab)) continue;
    const place = page(area.id);
    // A tab is called as the system of the PC calls it.
    const label = place && (area.tab === 'settings' ? area.title : place.trail);
    // An area may name its own page among its parts: the page takes its words, and is not listed a second time.
    const isPage = (entry: { label: string; path: string[] }) => entry.label === label && [pc.name, ...entry.path].join('/') === place?.path.join('/');
    const own = (area.search ?? []).filter(isPage).map(({ words }) => words);
    if (place && label) items.push({ key: `page:${area.id}`, pc: pc.name, kind: 'settings', label, words: [area.id, ...own].join(' '), trail: place.trail, path: place.path, icon: area.icon, absent: why(area.needs) });
    for (const entry of (area.search ?? []).filter((one) => !isPage(one) && (!one.pc || one.pc === pc.name))) {
      // Two things of one PC, projects, may have the same name.
      items.push({ key: `part:${area.id}:${entry.pc ? entry.path.join('/') : entry.label}`, pc: pc.name, kind: 'settings', label: entry.label, words: entry.words, trail: place?.trail ?? area.title, path: [pc.name, ...entry.path], icon: area.icon, absent: why(area.needs) });
    }
  }
  for (const { id, title, words } of SEARCHED) {
    const place = page(id);
    if (place) items.push({ key: `page:${id}`, pc: pc.name, kind: 'settings', label: title, words, trail: place.trail, path: place.path });
  }
  for (const row of rows) {
    const place = page(row.panel);
    if (place) items.push({ key: `row:${row.id}`, pc: pc.name, kind: 'settings', label: row.label, words: row.words, trail: place.trail, path: place.path, row: { panel: row.panel, id: row.id } });
  }
  for (const meta of state.actions.values()) {
    const place = page(meta.panel);
    if (place && !INNER.test(meta.id)) {
      items.push({ key: `act:${meta.id}`, pc: pc.name, kind: 'actions', label: meta.title, words: `${meta.words} ${meta.id}`, trail: place.trail, path: place.path, absent: why([...meta.needs, ...(place.needs ?? [])]) });
    }
  }
  return items;
}

const MIN_NAME = 2;
/** Their name is their key, so one that he pinned needs no look-up. */
const BY_NAME = ['services', 'containers', 'processes'];

/** Names from the PC itself: what is there now while he types, and before that what he has pinned or opened last (`kept`). */
function useNames(pc: Pc, state: LinkState | undefined, on: boolean, q: string, kept: string[]): Item[] {
  const typing = on && q.length >= MIN_NAME;
  const wanted = (...pages: string[]) => ({ pc: pc.name, pause: !typing && !(on && kept.some((key) => pages.includes(key.split(':')[0]))) });
  const procs = useTopicState('procs', { sort: 'cpu', q, tree: false }, wanted()).data as { rows: { pid: number; name: string }[] } | null;
  const services = useTopicState('services', { scope: 'system', q }, wanted()).data as { rows: { unit: string; desc: string }[] } | null;
  const containers = useTopicState('containers', {}, wanted()).data as { rows: { name: string; image: string }[] } | null;
  const apps = useTopicState('apps', {}, wanted('apps')).data as { rows: { id: string; name: string }[] } | null;
  const networks = useTopicState('net_saved', {}, wanted('wifi', 'addresses')).data as { rows: { uuid: string; name: string; type: string }[] } | null;
  const bt = useTopicState('bt', {}, wanted('bluetooth')).data as { devices: { address: string; name: string }[] } | null;
  return useMemo(() => {
    if (!on) return [];
    const where = places(pc, state);
    const item = (page: string, kind: Item['kind'], key: string, label: string, words: string): Item[] => {
      const place = where.get(page);
      return place && label ? [{ key: `${page}:${key}`, pc: pc.name, kind, label, words, trail: place.trail, path: place.path }] : [];
    };
    const looked = [
      ...(apps?.rows ?? []).flatMap((row) => item('apps', 'apps', row.id, row.name, 'app program')),
      ...(networks?.rows ?? []).flatMap((row) => item(row.type.includes('wireless') || row.type === 'wifi' ? 'wifi' : 'addresses', 'settings', row.uuid, row.name, 'network')),
      ...(bt?.devices ?? []).flatMap((row) => item('bluetooth', 'settings', row.address, row.name, 'bluetooth device')),
    ];
    if (!typing) {
      const named = kept.map((key) => [key.split(':')[0], key.slice(key.indexOf(':') + 1)]).filter(([page]) => BY_NAME.includes(page));
      return [...looked.filter(({ key }) => kept.includes(key)), ...named.flatMap(([page, name]) => item(page, 'actions', name, name, ''))];
    }
    return [
      ...looked,
      ...(services?.rows ?? []).flatMap((row) => item('services', 'actions', row.unit, row.unit, row.desc)),
      ...(containers?.rows ?? []).flatMap((row) => item('containers', 'actions', row.name, row.name, `container ${row.image}`)),
      ...[...new Map((procs?.rows ?? []).map((row) => [row.name, row])).values()].flatMap((row) => item('processes', 'actions', row.name, row.name, 'process program running')),
    ];
  }, [on, typing, kept, pc, state?.ready, procs, services, containers, apps, networks, bt]);
}

/** Everything that can be found on one PC: its pages, settings, actions, and what is there by name (`kept`: the keys of what he has pinned or opened there;
 *  the same array while nothing in it changes). `missed`: its settings could not be read, so no search finds them. */
export function usePcItems(pc: Pc, open: boolean, text: string, kept: string[]): { items: Item[]; missed: boolean } {
  const states = useAllStates();
  const state = states.get(pc.name);
  const [rows, setRows] = useState<SettingIndexEntry[]>([]);
  const [missed, setMissed] = useState(false);
  const unlocked = state?.state === 'ready' && state.unlocked;
  useEffect(() => {
    if (!open || !unlocked) return undefined;
    let mine = true;
    getLinks().find((link) => link.pc.name === pc.name)?.request('settings.index', {})
      .then((found) => { if (mine && Array.isArray(found)) { setRows(found as SettingIndexEntry[]); setMissed(false); } },
        () => { if (mine) setMissed(true); });
    return () => { mine = false; };
  }, [open, unlocked, pc.name]);
  const known = state?.ready ?? null;
  // `unlocked` also for the areas: a locked PC takes back the names that they give (the last projects).
  const fixedItems = useMemo(() => (state && known ? fixed(pc, state, unlocked ? rows : []) : []), [pc, known, state?.caps, state?.actions, rows, unlocked]);
  const names = useNames(pc, state, open && Boolean(unlocked), text.trim(), kept);
  const items = useMemo(() => [...fixedItems, ...names], [fixedItems, names]);
  return { items, missed };
}
