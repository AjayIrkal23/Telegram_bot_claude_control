// The PCs of a stage (made-up ones beside those of pcs.json) and what the PC that delivers the page says of the others
// (topic `pcs`, contracts 27.6).
import { readFileSync } from 'node:fs';

const BUILD = JSON.parse(readFileSync(new URL('../../changes.json', import.meta.url), 'utf8'))[0].build;
const now = () => Math.round(Date.now() / 1000);

/** A PC that no file knows; `shared` as the only choice is how one is made for others. */
export const madeUp = (name, over = {}) => ({
  name, host: `${name}.example.in`, system: 'linux', shared: false, letter: name[0].toUpperCase(), shape: over.shared ? 'square' : 'circle', place: '', ...over,
});

export const FIVE = [madeUp('attic'), madeUp('shed'), madeUp('studio', { shared: true }), madeUp('garage'), madeUp('cellar')];
export const TWENTY = Array.from({ length: 20 }, (_, i) => madeUp(`machine${i + 1}`, { shared: i % 5 === 4 }));

/** `list`: names of pcs.json or PCs of `madeUp`; without one those of pcs.json. */
export const listOf = (list, registry) => (list ?? registry.pcs).map((one) => (typeof one === 'string' ? registry.pcs.find(({ name }) => name === one) ?? madeUp(one) : one));

/** One other PC in the list of the serving one. */
export const peer = (pc, over = {}) => ({
  name: pc.name, host: pc.host, root_pub: 'B'.repeat(87), shared: pc.shared, system: pc.system ?? 'linux', since: now() - 86_400 * 3, online: true, away: false,
  heard: now(), page: 'mine', claims_alone: false, outdated: null, build: BUILD, bot: { id: 1, username: 'ajays_pc_bot', state: 'ok' }, old_token: false, others: [], ...over,
});

/** The topic as the PC `me` of `list` sends it: all well, an installer that it can hand out, no invitation. */
export const pcsTopic = (list, me, over = {}) => ({
  me: { name: me.name, host: me.host, shared: me.shared, system: me.system ?? 'linux', build: BUILD },
  listing: (list.find((one) => !one.shared) ?? list[0]).host,
  peers: list.filter((one) => one.name !== me.name).map((one) => peer(one)),
  invite: null, joining: null,
  bot: { id: 1, username: 'ajays_pc_bot', state: 'ok', names: list.map((one) => one.name), old: [] },
  installer: { path: '/var/lib/vpc/installer/vpc_2026.12.24_amd64.deb', size: 48 * 1024 * 1024, sha256: 'a3'.repeat(32) },
  ...over,
});
