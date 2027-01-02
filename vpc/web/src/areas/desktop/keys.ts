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

/** GNOME names a sign by a word. */
const SIGNS: Record<string, string> = {
  ',': 'comma', '.': 'period', '/': 'slash', '\\': 'backslash', '-': 'minus', '+': 'plus', '=': 'equal', ';': 'semicolon', "'": 'apostrophe',
  '`': 'grave', '[': 'bracketleft', ']': 'bracketright',
};
/** What he types and moves with. As a shortcut on its own such a key would no longer reach any program; GNOME's settings refuse it as well. */
const TYPED = new Set([...Object.values(SIGNS), 'space', 'home', 'end', 'left', 'right', 'up', 'down', 'page_up', 'page_down', 'tab', 'return', 'kp_enter',
  'backspace', 'delete']);

function nameOf(key: string): string | null {
  const typed = SIGNS[key.trim()] ?? key.trim().replace(/ /g, '_');
  if (!/^[A-Za-z0-9_]{1,40}$/.test(typed)) return null;
  return typed.length === 1 ? typed.toLowerCase() : typed;            // GNOME stores "<Super>e", a phone likes to write "E"
}

/** This key needs Super, Ctrl or Alt, and none is held. */
export function needsMore(modifiers: Modifiers, key: string): boolean {
  const name = nameOf(key);
  return name !== null && (name.length === 1 || TYPED.has(name.toLowerCase())) && !modifiers.superKey && !modifiers.ctrl && !modifiers.alt;
}

/** The other way round; null when the key is not one that GNOME could name, or one that he could then no longer type. */
export function accelerator(modifiers: Modifiers, key: string): string | null {
  const name = nameOf(key);
  if (name === null || needsMore(modifiers, key)) return null;
  return `${modifiers.superKey ? '<Super>' : ''}${modifiers.ctrl ? '<Control>' : ''}${modifiers.alt ? '<Alt>' : ''}${modifiers.shift ? '<Shift>' : ''}${name}`;
}
