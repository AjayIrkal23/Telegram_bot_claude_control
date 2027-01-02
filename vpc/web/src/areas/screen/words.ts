import { inTelegram, useSystem } from '../../core/index.ts';
import type { Over } from './types/view.ts';

/** Keys as he reads them. The name of the Super key belongs to the system of the PC; everything else is the same on every keyboard. */
export type Combo = { id: string; label: string; code: string; mods?: string[] };

export function useKeyNames() {
  const { superKey } = useSystem();
  return {
    superKey,
    /** What a computer's browser keeps for itself, and a phone has no keys for. */
    combos: [
      { id: 'alt-tab', label: 'Alt+Tab', code: 'Tab', mods: ['AltLeft'] },
      { id: 'super', label: superKey, code: 'MetaLeft' },
      { id: 'cad', label: 'Ctrl+Alt+Del', code: 'Delete', mods: ['ControlLeft', 'AltLeft'] },
      { id: 'ctrl-w', label: 'Ctrl+W', code: 'KeyW', mods: ['ControlLeft'] },
      { id: 'cat', label: 'Ctrl+Alt+T', code: 'KeyT', mods: ['ControlLeft', 'AltLeft'] },
      { id: 'print', label: 'Print screen', code: 'PrintScreen' },
    ] satisfies Combo[],
    /** The second row above a phone's keyboard. */
    more: [
      ...['C', 'V', 'X', 'Z', 'A', 'S', 'F'].map((letter) => ({ id: `ctrl-${letter}`, label: `Ctrl+${letter}`, code: `Key${letter}`, mods: ['ControlLeft'] })),
      ...Array.from({ length: 12 }, (_, i) => ({ id: `F${i + 1}`, label: `F${i + 1}`, code: `F${i + 1}` })),
      ...['Home', 'End', 'PageUp', 'PageDown', 'Insert', 'Delete'].map((code) => ({ id: code, label: code.replace('Page', 'Page '), code })),
    ] as Combo[],
  };
}

/** What stands over the picture when there is none, and the one thing to do about it. */
export function overText(over: Over, pc: string, text: string): string {
  switch (over) {
    case 'locked': return `${pc}'s desktop is locked.`;
    case 'app_locked': return `${pc} is locked.`;
    case 'logout': return text || `Nobody is logged in at ${pc}, so there is no desktop.`;
    case 'monitor_gone': return text || 'This monitor is not connected any more.';
    case 'no_codec': return inTelegram ? 'This app cannot show the screen here. Open in a browser.' : 'This browser cannot show the live screen. Try Chrome or Edge.';
    case 'stopped': return text || 'The picture has stopped.';
    case 'refused': return text || `${pc} could not open this screen.`;
  }
}

export const DIRECT = 'Direct';
export const RELAY = 'Through the server';
export const RELAY_LONG = 'Through the server (about 0.4\u00a0s)';
