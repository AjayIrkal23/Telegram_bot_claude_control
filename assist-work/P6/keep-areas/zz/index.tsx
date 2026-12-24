// Only for my pictures: hands the page's `keepPicture` to the scenes. Never copied into the repository.
import { keepPicture, type AreaDef } from '../../core/index.ts';

(window as unknown as { keepPicture: typeof keepPicture }).keepPicture = keepPicture;
const area: AreaDef = { id: 'zz', tab: 'settings', group: 'desktop', title: 'Demo', icon: () => null, order: 999, Page: () => null };
export default area;
