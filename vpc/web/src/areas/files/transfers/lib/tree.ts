import type { Picked } from '../types.ts';

const empty = (): Picked => ({ files: [], folders: [], left: [] });
const ESCAPES = new Set(['', '.', '..']);

export const pickedFiles = (files: File[]): Picked => ({ ...empty(), files: files.map((file) => ({ file, folders: [] })) });

/** From `<input webkitdirectory>`: each file says the way to it. A browser that gave plain files instead has said none. Empty folders it never tells. */
export function pickedFolder(files: File[]): Picked {
  const picked = empty();
  const known = new Set<string>();
  for (const file of files) {
    const way = file.webkitRelativePath || file.name;
    const folders = way.split('/').slice(0, -1);
    // A folder called ".." would lead out of the one that he has chosen.
    if (folders.some((name) => ESCAPES.has(name))) { picked.left.push({ name: way, why: 'its folder has no real name' }); continue; }
    folders.forEach((_, i) => {
      const upTo = folders.slice(0, i + 1);
      const key = upTo.join('/');
      if (!known.has(key)) { known.add(key); picked.folders.push(upTo); }
    });
    picked.files.push({ file, folders });
  }
  return picked;
}

const fileOf = (entry: FileSystemFileEntry): Promise<File> => new Promise((done, fail) => { entry.file(done, fail); });

/** A folder gives its entries in portions, and none when all have come. */
async function inside(entry: FileSystemDirectoryEntry): Promise<FileSystemEntry[]> {
  const reader = entry.createReader();
  const all: FileSystemEntry[] = [];
  for (;;) {
    const some = await new Promise<FileSystemEntry[]>((done, fail) => { reader.readEntries(done, fail); });
    if (!some.length) return all;
    all.push(...some);
  }
}

/** Files and folders that were let go over the page. The entries have to be asked for at once: after the event the browser forgets them. */
export function pickedDrop(data: DataTransfer): Promise<Picked> {
  const items = [...data.items].filter(({ kind }) => kind === 'file');
  const entries = items.map((item) => item.webkitGetAsEntry?.() ?? null);
  const plain = items.map((item, i) => (entries[i] ? null : item.getAsFile())).filter((file) => file !== null);
  return (async () => {
    const picked = pickedFiles(plain);
    const walk = async (entry: FileSystemEntry, folders: string[]): Promise<void> => {
      if (ESCAPES.has(entry.name)) { picked.left.push({ name: [...folders, entry.name].join('/'), why: 'it has no real name' }); return; }
      try {
        if (entry.isFile) { picked.files.push({ file: await fileOf(entry as FileSystemFileEntry), folders }); return; }
        const way = [...folders, entry.name];
        picked.folders.push(way);
        for (const one of await inside(entry as FileSystemDirectoryEntry)) await walk(one, way);
      } catch { picked.left.push({ name: [...folders, entry.name].join('/'), why: 'this device cannot read it' }); }
    };
    for (const entry of entries) if (entry) await walk(entry, []);
    return picked;
  })();
}

export const sizeOf = ({ files }: Picked): number => files.reduce((sum, { file }) => sum + file.size, 0);
