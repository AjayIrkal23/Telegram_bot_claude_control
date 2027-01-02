import { IconKeyboard, IconSend2 } from '@tabler/icons-react';
import { useLayoutEffect, useRef, type Ref } from 'react';
import { Button } from '../../../core/index.ts';
import type { Stage } from '../stage.ts';
import css from './input.module.css';
import { difference, straight } from './typing.ts';

const MOST_LINES = 5;
/** An iPhone turns quotes and dashes into typographic ones also where correcting is switched off. */
const isApple = (): boolean => /iPhone|iPad|iPod/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);

/** A line that he writes here and sends as a whole: correcting, writing with a swipe and dictating work as everywhere on his phone, and no letter waits for the PC. */
export function LineField({ stage, text, setText, name, disabled, onSent, onKeys, onFocus, onBlur, ref }: {
  stage: Stage | null; text: string; setText: (text: string) => void; name: string; disabled: boolean; onSent: (text: string) => void; onKeys: () => void;
  onFocus: () => void; onBlur: () => void; ref: Ref<HTMLTextAreaElement>;
}) {
  const own = useRef<HTMLTextAreaElement | null>(null);
  useLayoutEffect(() => {
    const fit = () => {
      const field = own.current!;
      field.style.height = 'auto';
      const line = parseFloat(getComputedStyle(field).lineHeight) || 20;
      field.style.height = `${Math.min(field.scrollHeight, line * MOST_LINES + field.offsetHeight - field.clientHeight + line)}px`;
    };
    fit();
    window.addEventListener('resize', fit);                 // turned, the same words need another number of lines
    return () => window.removeEventListener('resize', fit);
  }, [text]);
  const send = () => {
    if (disabled || !stage?.line(text)) return;            // the connection may have gone a moment ago: then his words stay
    onSent(text);
    setText('');
    own.current?.focus();
  };
  const change = (next: string) => {
    const now = stage?.get();
    if (now?.ctrl || now?.alt) { stage!.type(difference(text, next)); return; }        // a held Ctrl and a letter: a key, not a part of the line
    setText(isApple() ? straight(next) : next);
  };
  return (
    // A tap on a button leaves the focus in the field, or the phone's keyboard closes.
    <form className={css.line} onSubmit={(event) => { event.preventDefault(); send(); }}
      onPointerDown={(event) => { if (event.target !== own.current) event.preventDefault(); }}>
      <Button kind="plain" icon={IconKeyboard} label="Type key by key" onClick={onKeys} />
      <textarea ref={(element) => { own.current = element; if (typeof ref === 'function') ref(element); else if (ref) ref.current = element; }}
        rows={1} value={text} aria-label={name} placeholder="Type a command here" enterKeyHint="send" autoCapitalize="off" autoComplete="off" autoCorrect="off"
        spellCheck={false} onChange={(event) => change(event.target.value)} onFocus={onFocus} onBlur={onBlur}
        onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); send(); } }} />
      <Button submit kind="primary" icon={IconSend2} label="Send" disabled={disabled} />
    </form>
  );
}
