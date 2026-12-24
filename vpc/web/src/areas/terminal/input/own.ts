/** The few keys of a computer that the app keeps for itself while a terminal has the focus; everything else goes to the PC. */
export type OwnKey = 'next' | 'previous' | 'split' | 'find' | 'copy' | 'editor' | 'history';

const WITH_SHIFT: Record<string, OwnKey> = { ArrowRight: 'next', ArrowLeft: 'previous', KeyE: 'split', KeyF: 'find', KeyC: 'copy', ArrowUp: 'history' };

export function ownKey({ ctrlKey, shiftKey, altKey, metaKey, code }: Pick<KeyboardEvent, 'ctrlKey' | 'shiftKey' | 'altKey' | 'metaKey' | 'code'>): OwnKey | null {
  if (!ctrlKey || altKey || metaKey) return null;
  if (shiftKey) return WITH_SHIFT[code] ?? null;
  return code === 'Backquote' ? 'editor' : null;
}
