/** The words for one PC, two or many. Nothing else says "both PCs": a list of another length would make it wrong. */
export const allPcs = (names: string[]): string => (names.length === 1 ? names[0] : names.length === 2 ? 'both PCs' : 'all PCs');

export const searchWords = (names: string[]): string => `Search ${allPcs(names)}`;

/** Where something happens, up to two by their names: "On mercy and girni", "On all PCs". */
export const onPcs = (names: string[]): string => `On ${names.length > 2 ? allPcs(names) : names.join(' and ')}`;
