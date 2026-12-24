import { getLinks } from '../state/app.ts';
import { store } from '../state/store.ts';

export const searchOpen = store(false);
export const openSearch = (): void => searchOpen.set(true);
export const closeSearch = (): void => searchOpen.set(false);

export function searchName(): string {
  const links = getLinks();
  return links.length === 1 ? `Search ${links[0].pc.name}` : links.length === 2 ? 'Search both PCs' : 'Search all PCs';
}
