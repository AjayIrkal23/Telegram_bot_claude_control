import type { AreaDef } from '../types/area.ts';
import type { Link } from '../types/link.ts';
import type { Config, Pc } from '../types/pc.ts';

/** What the page was started with: `config.json`, one link for each PC that this page may reach, and the areas. */
type App = { config: Config; links: Map<string, Link>; areas: AreaDef[] };

let app: App = { config: { pc: '', build: '', bot: '', caa: true, pcs: [] }, links: new Map(), areas: [] };

export function startApp(config: Config, links: Link[], areas: AreaDef[]): void {
  app = {
    config, links: new Map(links.map((link) => [link.pc.name, link])),
    areas: [...areas].sort((a, b) => a.order - b.order),
  };
}

export const getConfig = (): Config => app.config;
export const getAreas = (): AreaDef[] => app.areas;
export const getLinks = (): Link[] => [...app.links.values()];
export const findLink = (name: string): Link | undefined => app.links.get(name);

/** The PCs that the page of `config.pc` may reach: the first one's page serves all, every other only itself (contracts 2). */
export const reachable = ({ pc, pcs }: Config): Pc[] => (pc === pcs[0]?.name ? pcs : pcs.filter(({ name }) => name === pc));

/** A PC's page of its own, for the time when the first one is off. The first needs none. */
export const hasOwnPage = (pc: Pc): boolean => getConfig().pcs[0]?.name !== pc.name;
