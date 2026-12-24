/** Where something lies. `b`: its bytes (b64u), when the text cannot say them because the name is no UTF-8. */
export type Ref = { path: string; b?: string };

export type Kind = 'dir' | 'file' | 'link' | 'other';
/** An entry of `files.list` (contracts 10.3). */
export type Entry = { name: string; b?: string; type: Kind; size: number; mtime: number; mode: string; owner: string; target?: string };
export type Listing = { path: string; path_b?: string; parent: string | null; parent_b?: string; entries: Entry[]; total: number; page_size: number };
export type Stat = Entry & { path: string; path_b?: string; group: string; mime: string; can_read: boolean; can_write: boolean };
export type Piece = { text?: string; b64?: string; size: number; binary: boolean; sha256?: string };
export type Place = { id: 'home' | 'projects' | 'downloads' | 'trash' | 'drives' | 'root'; name: string; path?: string };
export type Trashed = { uri: string; name: string; path: string; type: 'dir' | 'file'; size: number; deleted: string };
export type Drive = { id: string; name: string; size: number; mounted_at: string | null; removable: boolean; locked: boolean };
export type FoundRow = { path: string; path_b?: string; type: Kind; size: number; mtime: number; line?: number; text?: string };
export type SizeRow = { path: string; path_b?: string; bytes: number };

/** An entry with where it lies, from a folder or from a search. */
export type Item = Pick<Entry, 'name' | 'type' | 'size' | 'mtime' | 'target'> & { ref: Ref };

/** What lies over the page: something to say or to choose about these items. */
export type Ask =
  | { kind: 'item' | 'rename' | 'copy' | 'move' | 'delete' | 'mode' | 'owner' | 'stat' | 'print'; items: Item[] }
  | { kind: 'folder' | 'mkdir' | 'sort' }
  | { kind: 'root'; ref: Ref; why?: string };

/** How he wants to see folders, kept on this device. */
export type Look = { sort: 'name' | 'size' | 'mtime'; desc: boolean; hidden: boolean };

/** One file on its way to a PC. */
export type Upload = {
  id: number; pc: string; file: File; name: string; dir: Ref; root: boolean; replace: boolean;
  state: 'waits' | 'runs' | 'again' | 'taken' | 'done' | 'failed' | 'stopped';
  sent: number; error: string;
};
