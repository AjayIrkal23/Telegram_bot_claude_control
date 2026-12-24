import type { AreaDef } from './types/area.ts';

const modules = import.meta.glob<{ default: AreaDef | AreaDef[] }>('../areas/*/index.tsx', { eager: true });

/** Every area that lies in `src/areas/` when the page is built. None at all is fine too. */
export const loadAreas = (): AreaDef[] => Object.values(modules).flatMap((module) => module.default);
