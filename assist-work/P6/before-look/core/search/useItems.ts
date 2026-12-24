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

/** Actions that belong to a thing on their page, or to the app itself: alone they mean nothing. */
const INNER = /^(change|job|settings|files|rfiles|code|term|bt\.answer|vpc\.prefs|vpc\.audit|power\.impact|apps\.icons|pkg\.simulate|speed\.history|net\.history|screen\.open)/;

type Place = { path: string[]; trail: string; needs?: string[] };

/** Where a page of this PC stands, for every `panel` of the registry and of a settings row. */
function places(pc: Pc, state?: LinkState): Map<string, Place> {
  const found = new Map<string, Place>(tabsOf(pc, state).map(({ id, title }) => [id, { path: [pc.name, id], trail: title }]));
  for (const area of getAreas()) {
    if (area.tab !== 'settings' || !serves(state, area.id)) continue;
    const group = GROUPS.find(({ id }) => id === area.group)?.title;
    found.set(area.id, { path: [pc.name, 'settings', area.id], trail: ['Settings', group, area.title].filter(Boolean).join(' › '), needs: area.needs });
  }
  for (const { id, title } of CORE_PAGES) if (serves(state, id)) found.set(id, { path: [pc.name, 'settings', id], trail: `Settings › ${title}` });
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
    if (place) items.push({ key: `page:${area.id}`, pc: pc.name, kind: 'settings', label: area.tab === 'settings' ? area.title : place.trail, words: area.id, trail: place.trail, path: place.path, icon: area.icon, absent: why(area.needs) });
    for (const [i, entry] of (area.search ?? []).entries()) {
      items.push({ key: `part:${area.id}:${i}`, pc: pc.name, kind: 'settings', label: entry.label, words: entry.words, trail: place?.trail ?? area.title, path: [pc.name, ...entry.path], icon: area.icon, absent: why(area.needs) });
    }
  }
  for (const { id, title, words, icon } of CORE_PAGES) {
    const place = page(id);
    if (place) items.push({ key: `page:${id}`, pc: pc.name, kind: 'settings', label: title, words, trail: place.trail, path: place.path, icon });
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

/** Names from the PC itself: what is there now, looked up only while he types. */
function useNames(pc: Pc, state: LinkState | undefined, on: boolean, q: string): Item[] {
  const opts = { pc: pc.name, pause: !on };
  const procs = useTopicState('procs', { sort: 'cpu', q, tree: false }, opts).data as { rows: { pid: number; name: string }[] } | null;
  const services = useTopicState('services', { scope: 'system', q }, opts).data as { rows: { unit: string; desc: string }[] } | null;
  const containers = useTopicState('containers', {}, opts).data as { rows: { name: string; image: string }[] } | null;
  const apps = useTopicState('apps', {}, opts).data as { rows: { id: string; name: string }[] } | null;
  const networks = useTopicState('net_saved', {}, opts).data as { rows: { uuid: string; name: string; type: string }[] } | null;
  const bt = useTopicState('bt', {}, opts).data as { devices: { address: string; name: string }[] } | null;
  return useMemo(() => {
    if (!on) return [];
    const where = places(pc, state);
    const item = (page: string, kind: Item['kind'], key: string, label: string, words: string): Item[] => {
      const place = where.get(page);
      return place && label ? [{ key: `${page}:${key}`, pc: pc.name, kind, label, words, trail: place.trail, path: place.path }] : [];
    };
    return [
      ...(apps?.rows ?? []).flatMap((row) => item('apps', 'apps', row.id, row.name, 'app program')),
      ...(services?.rows ?? []).flatMap((row) => item('services', 'actions', row.unit, row.unit, row.desc)),
      ...(containers?.rows ?? []).flatMap((row) => item('containers', 'actions', row.name, row.name, `container ${row.image}`)),
      ...(networks?.rows ?? []).flatMap((row) => item(row.type.includes('wireless') || row.type === 'wifi' ? 'wifi' : 'addresses', 'settings', row.uuid, row.name, 'network')),
      ...(bt?.devices ?? []).flatMap((row) => item('bluetooth', 'settings', row.address, row.name, 'bluetooth device')),
      ...[...new Map((procs?.rows ?? []).map((row) => [row.name, row])).values()].flatMap((row) => item('processes', 'actions', row.name, row.name, 'process program running')),
    ];
  }, [on, pc, state?.ready, procs, services, containers, apps, networks, bt]);
}

const MIN_NAME = 2;

/** Everything that can be found on one PC: its pages, settings, actions, and, from two letters on, what is there by name. */
export function usePcItems(pc: Pc, open: boolean, text: string): Item[] {
  const states = useAllStates();
  const state = states.get(pc.name);
  const [rows, setRows] = useState<SettingIndexEntry[]>([]);
  const unlocked = state?.state === 'ready' && state.unlocked;
  useEffect(() => {
    if (!open || !unlocked) return undefined;
    let mine = true;
    getLinks().find((link) => link.pc.name === pc.name)?.request('settings.index', {})
      .then((found) => { if (mine && Array.isArray(found)) setRows(found as SettingIndexEntry[]); }, () => {});
    return () => { mine = false; };
  }, [open, unlocked, pc.name]);
  const known = state?.ready ?? null;
  const items = useMemo(() => (state && known ? fixed(pc, state, rows) : []), [pc, known, rows]);
  const names = useNames(pc, state, open && Boolean(unlocked) && text.trim().length >= MIN_NAME, text.trim());
  return useMemo(() => [...items, ...names], [items, names]);
}
