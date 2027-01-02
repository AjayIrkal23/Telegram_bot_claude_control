import { useRef, useState } from 'react';
import { Button, isPhone, Sheet, usePc } from '../../../core/index.ts';
import { clean } from '../input/typing.ts';
import css from './parts.module.css';

const MOST = 1_000_000;                 // characters, as `term.paste` takes them

/** Paste: a field, because an app may not read the clipboard by itself, or the lines that he has pasted already and has to say yes to. */
export function PasteSheet({ given, title, onPaste, onClose }: { given: string; title: string; onPaste: (text: string) => Promise<unknown>; onClose: () => void }) {
  const [text, setText] = useState(clean(given));
  const lines = text.replace(/\n$/, '').split('\n').length;
  const says = lines > 1 ? `Paste ${lines} lines` : 'Paste';
  // One way for the button and the key: a second or held key on a slow line would run the lines again in the shell.
  const going = useRef(false);
  const paste = async () => {
    if (going.current || !text || text.length > MOST) return;
    going.current = true;
    try { await onPaste(text); onClose(); } finally { going.current = false; }
  };
  return (
    <Sheet open onClose={onClose} title={given ? `Paste ${lines} lines into ${title}?` : `Paste into ${title}`} pc={usePc().name}
      actions={<Button kind="primary" disabled={!text || text.length > MOST} onClick={paste}>{says}</Button>}>
      <textarea className={css.paste} value={text} data-autofocus onChange={(event) => setText(clean(event.target.value))} aria-label="Text to paste" placeholder={isPhone ? 'Hold here and choose Paste' : 'Paste here'}
        rows={6} autoCapitalize="off" autoComplete="off" autoCorrect="off" spellCheck={false}
        onKeyDown={(event) => { if (event.key === 'Enter' && (event.ctrlKey || event.metaKey) && text) { event.preventDefault(); if (!event.repeat) void paste().catch(() => {}); } }} />
      {text.length > MOST && <p role="alert" className={css.wrong}>This is more than a million characters. Send it as a file.</p>}
      {lines > 1 && <p className={css.note}>It arrives as one paste. A program that does not know pastes runs each line at once.</p>}
    </Sheet>
  );
}
