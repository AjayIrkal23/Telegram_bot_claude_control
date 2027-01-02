import { useEffect, useRef, useState } from 'react';
import { go, isPhone, PcScope, toast, useAct, usePc, usePcs, useSession, useSystem, useTopic, type PcName } from '../../core/index.ts';
import { CommandSheet } from './commands/CommandSheet.tsx';
import { asksSecret, remember } from './commands/commands.ts';
import { History } from './history/History.tsx';
import { useRoom } from './hooks/useRoom.ts';
import { useStage } from './hooks/useStage.ts';
import { KeysField } from './input/KeysField.tsx';
import { LineField } from './input/LineField.tsx';
import type { OwnKey } from './input/own.ts';
import { ownKey } from './input/own.ts';
import { clean } from './input/typing.ts';
import { EditKeys } from './keys/EditKeys.tsx';
import { KeyBar, sendKey } from './keys/KeyBar.tsx';
import { isText, type RowKey } from './keys/keys.ts';
import { copyText } from './lib/copy.ts';
import { hasEditor, useFont } from './lib/kept.ts';
import { rootOf } from './lib/made.ts';
import css from './pane.module.css';
import { Bar } from './parts/Bar.tsx';
import { MoreSheet } from './parts/MoreSheet.tsx';
import { Notice } from './parts/Notice.tsx';
import { PasteSheet } from './parts/PasteSheet.tsx';
import { CopiedSheet, LinkSheet, PathSheet } from './parts/PathSheet.tsx';
import type { PathLink, TermRow } from './types/term.ts';

export type TerminalPaneProps = {
  pc: PcName; id: string;
  /** A path in the output that he wants to see in the editor. Without it the editor's own page opens. */
  onPath?: (path: string, line?: number, column?: number) => void;
  /** Whose terminal it is, when the page knows it already; else the pane looks it up. */
  root?: boolean;
  /** Another one is in front of it. It stays connected, so that it is there at once. */
  hidden?: boolean;
  /** The page around it is of another PC: its bar says whose terminal this is. */
  named?: boolean;
  /** Takes the keyboard of a computer when it appears. */
  focused?: boolean;
  /** Counts up when he chooses this one once more: it takes the keyboard again. */
  take?: number;
  onFocus?: () => void; onPrinted?: () => void; onBack?: () => void;
  /** It has ended well or was closed. */
  onGone?: () => void;
  /** Next tab, split and editor belong to the page around it. */
  onOwnKey?: (key: OwnKey) => void;
};

/** A whole terminal in a box of any size: picture, keys, history, find, commands, and connecting again by itself. It may stand twice on one page. */
export function TerminalPane(props: TerminalPaneProps) {
  const pc = usePcs().find(({ name }) => name === props.pc);
  return pc ? <PcScope pc={pc} className={css.scope}><Pane {...props} /></PcScope> : null;
}

type Over = { kind: 'history' | 'find' | 'commands' | 'more' | 'keys' } | { kind: 'paste' | 'copied' | 'link'; text: string } | { kind: 'path'; link: PathLink } | null;

function Pane({ id, onPath, root: given, hidden = false, named = false, focused = false, take, onFocus, onPrinted, onBack, onGone, onOwnKey }: TerminalPaneProps) {
  const pc = usePc();
  const act = useAct();
  const words = useSystem();
  const { actions, unlocked, state: session } = useSession();
  const claude = id.startsWith('c');
  const { data } = useTopic<{ rows: TermRow[] }>('terms', {}, { pause: hidden || claude });
  const row = unlocked ? data?.rows.find((one) => one.id === id) : undefined;     // its name and folder are not shown behind the lock
  const root = given ?? rootOf(id, data?.rows);
  const host = useRef<HTMLDivElement>(null);
  const lineField = useRef<HTMLTextAreaElement>(null);
  const keysField = useRef<HTMLTextAreaElement>(null);
  const [over, setOver] = useState<Over>(null);
  const [mode, setMode] = useState<'line' | 'keys'>('line');
  const [text, setText] = useState('');
  const [typing, setTyping] = useState(false);
  const [font, setFont] = useFont(isPhone);
  const pinched = useRef(font);
  const lost = useRef(0);
  const touch = isPhone;

  const input = () => (mode === 'line' ? lineField : keysField).current;
  const own = (key: OwnKey) => {
    if (key === 'copy') void copyText(stage?.selection() ?? '');
    else if (key === 'find' || key === 'history') setOver({ kind: key });
    else onOwnKey?.(key);
  };
  /** Several lines are shown first; one goes at once. */
  const paste = (pasted: string) => {
    const safe = clean(pasted);
    if (/\n./s.test(safe)) setOver({ kind: 'paste', text: safe });
    else stage?.put(safe.replace(/\n$/, ''));
  };
  const { stage, state } = useStage(host, {
    id, root, touch, font, hidden, on: {
      own: (event) => { const key = ownKey(event); if (key) own(key); return Boolean(key); },
      pasted: paste, back: () => setOver({ kind: 'history' }), hold: () => setOver({ kind: 'history' }),
      link: (address) => setOver({ kind: 'link', text: address }), path: (link) => setOver({ kind: 'path', link }), copied: (copy) => setOver({ kind: 'copied', text: copy }),
      tap: () => input()?.focus({ preventScroll: true }),
      pinch: (factor, done) => { setFont(pinched.current * factor); if (done) pinched.current = Math.round(pinched.current * factor); },
      lost: () => {
        if (Date.now() - lost.current <= 4000) return;
        lost.current = Date.now();
        toast(`Not sent: ${done ? `${title} has ended` : line.phase === 'locked' ? `${pc.name} is locked` : `${pc.name} does not answer`}.`, 'warn', pc.name);
      },
      unseen: () => onPrinted?.(),
    },
  });
  // Behind the lock the PC refuses its list, so nobody knows whose this terminal is and there is no stage: the page still says why.
  const shut = !unlocked && (session === 'ready' || session === 'locked');
  const line = state?.line ?? { phase: shut ? 'locked' as const : 'connecting' as const, title: '', state: null, status: null };
  const [met, setMet] = useState(false);
  useEffect(() => { if (line.phase === 'open') setMet(true); }, [line.phase]);
  // A control that he moves to in a pane that was behind keeps the keyboard: it is what brought the pane to the front. So does the button of
  // Commands or More that the browser gives it back to, when the keyboard was on it already as the sheet opened and it was closed with a key.
  // After the mouse an Escape alone would leave it there, and Space would open the sheet again.
  const came = useRef<EventTarget | null>(null);
  const sheet = useRef<string | undefined>(undefined);
  const byKey = useRef(false);
  const openSheet = (kind: 'commands' | 'more') => () => { byKey.current = Boolean(document.activeElement?.matches(':focus-visible')); setOver({ kind }); };
  useEffect(() => {
    const kept = came.current === document.activeElement || (byKey.current && (sheet.current === 'commands' || sheet.current === 'more') && document.activeElement?.matches('button:focus-visible'));
    came.current = null;
    sheet.current = over?.kind;
    if (focused && !hidden && !over && !touch && !kept) stage?.focus();
  }, [stage, focused, take, hidden, over, touch]);
  const done = line.phase === 'ended' || line.phase === 'gone';            // for good: nothing takes a key any more
  const old = (line.phase !== 'open' && line.phase !== 'ended') || undefined;   // the picture may no longer be so: grey, and no keys
  // Away, locked or refused. Not while it connects for the first time: that is over before he has read it.
  const off = (line.phase !== 'open' && (line.phase !== 'connecting' || met || Boolean(line.why))) || undefined;
  const past = over?.kind === 'history' || over?.kind === 'find';
  const writes = typing && !done;                                        // a field that is taken away does not say that it lost the cursor
  const { low } = useRoom(touch, writes, () => (document.activeElement as HTMLElement | null)?.blur());
  const covers = touch && !hidden && (writes || low);

  const title = row?.title || line.title || (claude ? 'Claude' : words.terminal);
  const folder = line.state?.folder || row?.folder || '';
  const close = () => { setOver(null); };
  const pasteInto = (what: string) => act(root ? 'term.root.paste' : 'term.paste', { id, text: what }, { quiet: false });
  const openPath = onPath ?? ((path: string, at?: number) => go([pc.name, 'files', 'code', path, ...(at ? [String(at)] : [])]));
  // What he runs takes the keyboard to the terminal, also from the keyboard.
  const run = (command: string) => { sheet.current = undefined; if (stage?.line(command)) { remember(pc.name, command); setText(''); } else setText(command); };
  const sent = (what: string) => { if (!asksSecret(stage?.screen() ?? '')) remember(pc.name, what); };
  /** While he writes a line a sign of the row belongs into it, where the cursor stands; and Tab and a new line need what he has written at the PC first. */
  const pressed = (key: RowKey) => {
    if (!stage) return;
    const field = mode === 'line' && text ? lineField.current : null;
    if (field && isText(key) && !state?.ctrl && !state?.alt) {
      field.setRangeText(key.text!, field.selectionStart, field.selectionEnd, 'end');
      setText(field.value);
      return;
    }
    if (field && (key.id === 'Tab' || key.id === 'NewLine')) { if (!stage.words(text)) return; setText(''); }
    sendKey(stage, key);
  };
  const code = hasEditor() && !root && actions.has('files.stat') ? () => openPath(folder) : undefined;

  return (
    <div className={css.pane} data-covers={covers || undefined} data-low={low || undefined} hidden={hidden}
      onFocusCapture={(event) => { if (!focused) came.current = event.target; onFocus?.(); }}>
      <Bar line={line} title={title} root={Boolean(root)} marked={covers || named} typing={writes} onBack={onBack} onCode={touch ? undefined : code}
        onHistory={() => setOver({ kind: 'history' })} onCommands={touch || done ? undefined : openSheet('commands')} onMore={openSheet('more')} />
      <div className={css.picture} data-keys="pc">
        <div className={css.ground} data-under={past || line.phase === 'gone' || undefined} data-sideways data-cut>
          {/* Grey is what may no longer be so. One that has ended is read and copied from as it stands. */}
          <div ref={host} className={css.host} data-old={old} aria-disabled={old} role="application" aria-label={`${title} on ${pc.name}`} />
        </div>
        {touch && !done && <KeysField ref={keysField} stage={stage} name={`Keyboard of ${pc.name}`} onPaste={paste} onFocus={() => setTyping(true)} onBlur={() => setTyping(false)} />}
        <Notice line={line} first={!met} onAgain={() => stage?.again()} onGone={() => onGone?.()} />
        {past && !hidden && (
          <History id={id} root={Boolean(root)} title={title} state={line.state} finding={over?.kind === 'find'} onClose={close} />
        )}
      </div>
      {touch && !done && (
        <div className={css.typing} role="toolbar" aria-label="Line and keys" aria-disabled={off} hidden={past}>
          {mode === 'line' ? (
            <LineField ref={lineField} stage={stage} text={text} setText={setText} name={`Command for ${title}`} disabled={line.phase !== 'open'} onSent={sent}
              onKeys={() => { setMode('keys'); keysField.current?.focus({ preventScroll: true }); }} onFocus={() => setTyping(true)} onBlur={() => setTyping(false)} />
          ) : (
            <div className={css.modes}>
              <button type="button" className={css.mode} onPointerDown={(event) => event.preventDefault()} onClick={() => { setMode('line'); setTimeout(() => lineField.current?.focus(), 0); }}>Line</button>
            </div>
          )}
          <KeyBar stage={stage} state={state} onEdit={() => setOver({ kind: 'keys' })} onKey={pressed}
            onDoes={(what) => {
              if (what === 'paste') setOver({ kind: 'paste', text: '' });
              else if (what === 'commands') setOver({ kind: 'commands' });
              else if (what === 'select') setOver({ kind: 'history' });
              else input()?.blur();
            }} />
        </div>
      )}
      {over?.kind === 'paste' && <PasteSheet given={over.text} title={title} onPaste={pasteInto} onClose={close} />}
      {over?.kind === 'copied' && unlocked && <CopiedSheet text={over.text} onClose={close} />}
      {over?.kind === 'link' && unlocked && <LinkSheet address={over.text} onClose={close} />}
      {over?.kind === 'path' && unlocked && <PathSheet link={over.link} folder={folder} root={Boolean(root)} onOpen={openPath} onClose={close} />}
      {over?.kind === 'commands' && <CommandSheet folder={folder} line={text} setLine={setText} onRun={run} onClose={close} />}
      <EditKeys open={over?.kind === 'keys'} onClose={close} />
      {over?.kind === 'more' && (
        <MoreSheet id={id} root={Boolean(root)} claude={claude} ended={done} title={title} folder={folder} font={font} touch={touch} onFont={setFont}
          onPaste={() => setOver({ kind: 'paste', text: '' })} onFind={() => setOver({ kind: 'find' })} onCommands={() => setOver({ kind: 'commands' })} onKeys={() => setOver({ kind: 'keys' })}
          onCopyScreen={line.phase === 'locked' ? undefined : () => void copyText(stage?.screen() ?? '', 'Copied the screen.')} onCode={() => openPath(folder)} onClosed={() => onGone?.()} onClose={close} />
      )}
    </div>
  );
}
