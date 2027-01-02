import { searchWords } from '../lib/pcwords.ts';
import { getLinks } from '../state/app.ts';
import { store } from '../state/store.ts';

export const searchOpen = store(false);
export const openSearch = (): void => searchOpen.set(true);
export const closeSearch = (): void => searchOpen.set(false);

export const searchName = (): string => searchWords(getLinks().map((link) => link.pc.name));
