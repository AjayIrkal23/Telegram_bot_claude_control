/** GNOME's "<Super><Shift>q" as he reads it, with the name that this PC's system gives the Super key. */
const WORDS: Record<string, string> = { primary: 'Ctrl', control: 'Ctrl', ctrl: 'Ctrl', alt: 'Alt', shift: 'Shift' };

export function keysText(binding: string, superKey: string): string {
  const parts: string[] = [];
  const rest = binding.replace(/<([A-Za-z0-9_]+)>/g, (_, name: string) => {
    parts.push(name.toLowerCase() === 'super' ? superKey : WORDS[name.toLowerCase()] ?? name);
    return '';
  });
  if (rest) parts.push(rest.length === 1 ? rest.toUpperCase() : rest.replace(/_/g, ' '));
  return parts.join(' + ') || 'Off';
}

export type Modifiers = { ctrl: boolean; alt: boolean; shift: boolean; superKey: boolean };
export const NONE: Modifiers = { ctrl: false, alt: false, shift: false, superKey: false };

/** The other way round; null when the key is not one that GNOME could name. */
export function accelerator(modifiers: Modifiers, key: string): string | null {
  const name = key.trim().replace(/ /g, '_');
  if (!/^[A-Za-z0-9_]{1,40}$/.test(name)) return null;
  return `${modifiers.superKey ? '<Super>' : ''}${modifiers.ctrl ? '<Control>' : ''}${modifiers.alt ? '<Alt>' : ''}${modifiers.shift ? '<Shift>' : ''}${name}`;
}
