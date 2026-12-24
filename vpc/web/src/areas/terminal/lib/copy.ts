import { toast } from '../../../core/index.ts';

/** Into the clipboard of this device, inside a tap or a key. Where the page may not, as in some of Telegram's windows, through a field. */
export async function copyText(text: string, what = 'Copied.'): Promise<void> {
  if (!text) { toast('Nothing is selected.'); return; }
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const field = Object.assign(document.createElement('textarea'), { value: text, readOnly: true });
    const before = document.activeElement as HTMLElement | null;
    (document.querySelector('dialog[open]') ?? document.body).append(field);         // an open sheet makes everything outside of it dead
    field.select();
    const done = document.execCommand('copy');
    field.remove();
    before?.focus();
    if (!done) { toast('This app may not write the clipboard. Select the text and copy it by hand.', 'warn'); return; }
  }
  toast(what);
}
