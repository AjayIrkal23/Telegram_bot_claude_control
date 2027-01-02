import { useEffect, useRef, useState } from 'react';
import { Button, isPhone, Sheet, toast, usePc } from '../../../core/index.ts';
import { clean, LONGEST, type Stage } from '../stage.ts';
import type { ViewerState } from '../types/view.ts';
import { NoInput } from './Notices.tsx';
import css from './sheets.module.css';

export type ClipSheetProps = {
  stage: Stage | null; view: ViewerState; open: boolean; onClose: () => void;
  /** Several lines that he has pasted into the picture: they go only when he says so. */
  pasted: string | null;
  /** The sheet was opened by [Copy from PC]. */
  copies: boolean;
};

/** Text in both directions. A browser gives its clipboard only to a paste of his own, and takes one only inside a tap. */
export function ClipSheet({ stage, view, open, onClose, pasted, copies }: ClipSheetProps) {
  const pc = usePc();
  const [text, setText] = useState('');
  const { asked } = view.clip;
  const found = view.phase === 'live' ? view.clip.text : null;       // a locked app shows nothing of the PC
  const [silent, setSilent] = useState(false);
  useEffect(() => { setSilent(false); if (open) setText(pasted ?? ''); }, [open, pasted]);
  const waited = useRef(asked);
  // The wait has ended with nothing: the PC said nothing, which otherwise looks like a dead button.
  useEffect(() => { setSilent(waited.current && !asked && found === null); waited.current = asked; }, [asked, found]);
  const paste = () => {
    stage?.put(text);                                                // which says when it is too long: then he keeps what he wrote
    if (clean(text).length <= LONGEST) onClose();
  };
  const lines = clean(text).trimEnd().split('\n').length;
  const ready = !stage?.hands.looks;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(found ?? '');
      toast('Copied.', 'info', pc.name);
    } catch {
      toast('This app may not write the clipboard. Mark the text and copy it.', 'warn', pc.name);
    }
  };
  return (
    <Sheet open={open} onClose={onClose} pc={pc.name} title={pasted ? `Paste ${lines} ${lines === 1 ? 'line' : 'lines'}?` : 'Clipboard'}>
      {!ready && <NoInput />}
      {!copies && (
        <form className={css.part} onSubmit={(event) => { event.preventDefault(); paste(); }}>
          <label>
            <span>{pasted ? `This goes to ${pc.name} as it stands here.` : `Paste the text for ${pc.name} here.`}</span>
            <textarea value={text} rows={4} onChange={(event) => setText(event.target.value)} data-autofocus={!isPhone || undefined}
              autoCapitalize="off" autoComplete="off" spellCheck={false} />
          </label>
          <Button submit wide kind="primary" disabled={!text || !ready}>Paste to {pc.name}</Button>
        </form>
      )}
      {!pasted && (
        <div className={css.part}>
          {found !== null && found !== '' && <textarea readOnly value={found} rows={4} aria-label={`Clipboard of ${pc.name}`} />}
          {found === '' && <p>There is no text in the clipboard of {pc.name}.</p>}
          {silent && <p role="status">{pc.name} did not answer.</p>}
          {found ? <Button wide kind="primary" onClick={copy}>Copy</Button> : null}
          <Button wide busy={asked} disabled={!ready} onClick={() => stage?.viewer.copy()}>Copy from {pc.name}</Button>
        </div>
      )}
    </Sheet>
  );
}
