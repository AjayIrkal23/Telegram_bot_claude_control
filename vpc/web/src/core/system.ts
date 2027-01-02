import { useLinkState, usePc, usePcs } from './state/hooks.ts';
import type { LinkState } from './types/link.ts';
import type { Pc, PcName } from './types/pc.ts';
import type { Paths, System, SystemWords } from './types/system.ts';

/** `root` finds the beginning that is no folder ("/", "C:\", "\\server\share\") and how long it is in the text. */
type Style = { slash: string; split: RegExp; root: (path: string) => { root: string; length: number }; validName: (name: string) => boolean };

function paths({ slash, split, root: rootOf, validName }: Style): Paths {
  const cut = (path: string) => {
    const { root, length } = rootOf(path);
    return { root, names: path.slice(length).split(split).filter(Boolean) };
  };
  /** The disk as it is called: "C:" without its slash; "/" has no other name. */
  const disk = (root: string) => (root.length > 1 ? root.slice(0, -1) : root);
  return {
    isAbsolute: (text) => rootOf(text).root !== '',
    parts: (path) => {
      const { root, names } = cut(path);
      return [...(root ? [{ name: disk(root), path: root }] : []), ...names.map((name, i) => ({ name, path: root + names.slice(0, i + 1).join(slash) }))];
    },
    join: (folder, name) => (folder === '' || folder.endsWith(slash) ? folder : folder + slash) + name,
    name: (path) => { const { root, names } = cut(path); return names.at(-1) ?? disk(root); },
    folder: (path) => { const { root, names } = cut(path); return root + names.slice(0, -1).join(slash); },
    validName,
  };
}

const MAX_NAME = 255;
const DOTS = new Set(['', '.', '..']);

const linux = paths({
  slash: '/', split: /\//,
  root: (path) => ({ root: path.startsWith('/') ? '/' : '', length: /^\/*/.exec(path)![0].length }),
  validName: (name) => !DOTS.has(name) && !/[/\0]/.test(name) && new TextEncoder().encode(name).length <= MAX_NAME,
});

/** Names of devices since DOS, with every ending too. */
const DEVICE = /^(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(\..*)?$/i;
const windows = paths({
  slash: '\\', split: /[\\/]/,
  root: (path) => {
    const drive = /^([a-z]:)[\\/]+/i.exec(path);
    if (drive) return { root: `${drive[1]}\\`, length: drive[0].length };
    const share = /^[\\/]{2}([^\\/]+)[\\/]+([^\\/]+)[\\/]*/.exec(path);
    return share ? { root: `\\\\${share[1]}\\${share[2]}\\`, length: share[0].length } : { root: '', length: 0 };
  },
  validName: (name) => !DOTS.has(name) && !/[<>:"/\\|?*\x00-\x1f]|[ .]$/.test(name) && !DEVICE.test(name) && name.length <= MAX_NAME,
});

const WORDS: Record<System, SystemWords> = {
  linux: { system: 'linux', terminal: 'Terminal', asRoot: 'As root', root: 'root', superKey: 'Super', pair: 'sudo vpc pair', path: linux },
  windows: { system: 'windows', terminal: 'PowerShell', asRoot: 'As administrator', root: 'administrator', superKey: 'Windows', pair: 'vpc pair', path: windows },
};

/** What the PC says of itself counts; before it has answered, what `config.json` says; without either it is Linux. */
export const systemOf = (pc: Pc, state?: LinkState): SystemWords => WORDS[state?.ready?.pc.system ?? pc.system ?? 'linux'] ?? WORDS.linux;

export function useSystem(pc?: PcName): SystemWords {
  const own = usePc();
  const all = usePcs();
  return systemOf(all.find(({ name }) => name === pc) ?? own, useLinkState(pc));
}

/** Whether this PC has the page (`ready.pages`). A PC that names none has them all; before it answers nobody knows better. */
export const serves = (state: LinkState | undefined, page: string): boolean => state?.ready?.pages?.includes(page) ?? true;

/** `registry.DESKTOP_PAGES` (system.test.tsx compares them): a PC without GNOME serves none of them, and says why. */
export const DESKTOP_PAGES = new Set(['screen', 'displays', 'mouse', 'keyboard', 'appearance', 'dock', 'multitasking', 'notifications',
  'search', 'apps', 'windows', 'clipboard', 'accessibility', 'privacy', 'sharing', 'color', 'accounts', 'guard']);
