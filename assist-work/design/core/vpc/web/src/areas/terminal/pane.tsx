import { useEffect, useRef, useState } from 'react';
import { go, isPhone, toast, useAct, usePc, usePcs, useSession, useSystem, useTopic, type PcName } from '../../core/index.ts';
import { PcScope } from '../../core/kit/PcBadge.tsx';
import { CommandSheet } from './commands/CommandSheet.tsx';
import { remember } from './commands/commands.ts';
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
/** The line that asks for a password. What he answers must not stand among the commands that he typed last. */
const SECRET = /(password|passwort|passphrase|passcode|\bpin\b|token|otp)[^:]*:\s*$/i;

function Pane({ id, onPath, root: given, hidden = false, named = false, focused = false, onFocus, onPrinted, onBack, onGone, onOwnKey }: TerminalPaneProps) {
  const pc = usePc();
  const act = useAct();
  const words = useSystem();
  const { actions } = useSession();
  const claude = id.startsWith('c');
  const { data } = useTopic<{ rows: TermRow[] }>('terms', {}, { pause: hidden || claude });
  const row = data?.rows.find((one) => one.id === id);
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
      lost: () => { if (Date.now() - lost.current > 4000) { lost.current = Date.now(); toast(`Not sent: ${pc.name} does not answer.`, 'warn', pc.name); } },
      unseen: () => onPrinted?.(),
    },
  });
  const line = state?.line ?? { phase: 'connecting' as const, title: '', state: null, status: null };
  const [met, setMet] = useState(false);
  useEffect(() => { if (line.phase === 'open') setMet(true); }, [line.phase]);
  useEffect(() => { if (focused && !hidden && !over && !touch) stage?.focus(); }, [stage, focused, hidden, over, touch]);
  const { low } = useRoom(touch, typing, () => (document.activeElement as HTMLElement | null)?.blur());
  const covers = touch && !hidden && (typing || low);

  const title = row?.title || line.title || (claude ? 'Claude' : words.terminal);
  const folder = line.state?.folder || row?.folder || '';
  const close = () => { setOver(null); };
  const pasteInto = (what: string) => act(root ? 'term.root.paste' : 'term.paste', { id, text: what }, { quiet: false });
  const openPath = onPath ?? ((path: string, at?: number) => go([pc.name, 'files', 'code', path, ...(at ? [String(at)] : [])]));
  const run = (command: string) => { stage?.line(command); remember(pc.name, command); setText(''); };
  const sent = (what: string) => { if (!SECRET.test(stage?.screen().split('\n').at(-1) ?? '')) remember(pc.name, what); };
  const code = hasEditor() && !root && actions.has('files.stat') ? () => openPath(folder) : undefined;

  return (
    <div className={css.pane} data-covers={covers || undefined} data-low={low || undefined} hidden={hidden} onFocusCapture={onFocus}>
      <Bar line={line} title={title} root={Boolean(root)} touch={touch} marked={covers || named} onBack={onBack} onCode={touch ? undefined : code}
        onHistory={() => setOver({ kind: 'history' })} onCommands={() => setOver({ kind: 'commands' })} onMore={() => setOver({ kind: 'more' })} />
      <div className={css.picture} data-keys="pc">
        <div className={css.ground} data-sideways data-cut>
          <div ref={host} className={css.host} data-old={line.phase !== 'open' || undefined} role="application" aria-label={`${title} on ${pc.name}`} />
        </div>
        {touch && <KeysField ref={keysField} stage={stage} name={`Keyboard of ${pc.name}`} onPaste={paste} onFocus={() => setTyping(true)} onBlur={() => setTyping(false)} />}
        <Notice line={line} first={!met} onAgain={() => stage?.again()} onGone={() => onGone?.()} />
        {(over?.kind === 'history' || over?.kind === 'find') && !hidden && (
          <History id={id} root={Boolean(root)} title={title} state={line.state} finding={over.kind === 'find'} onClose={close} />
        )}
      </div>
      {touch && (
        <div className={css.typing} hidden={over?.kind === 'history' || over?.kind === 'find'}>
          {mode === 'line' && (
            <LineField ref={lineField} stage={stage} text={text} setText={setText} name={`Command for ${title}`} disabled={line.phase !== 'open'} onSent={sent}
              onKeys={() => { setMode('keys'); keysField.current?.focus({ preventScroll: true }); }} onFocus={() => setTyping(true)} onBlur={() => setTyping(false)} />
          )}
          <div className={css.row}>
            {mode === 'keys' && <button type="button" className={css.mode} onPointerDown={(event) => event.preventDefault()} onClick={() => { setMode('line'); setTimeout(() => lineField.current?.focus(), 0); }}>Line</button>}
            <KeyBar stage={stage} state={state} onEdit={() => setOver({ kind: 'keys' })}
              onKey={(key) => {
                if (key.id === 'Tab' && mode === 'line' && text) { stage?.put(text); setText(''); }         // the shell can only complete what it has
                if (stage) sendKey(stage, key);
              }}
              onDoes={(what) => {
                if (what === 'paste') setOver({ kind: 'paste', text: '' });
                else if (what === 'commands') setOver({ kind: 'commands' });
                else if (what === 'select') setOver({ kind: 'history' });
                else input()?.blur();
              }} />
          </div>
        </div>
      )}
      {over?.kind === 'paste' && <PasteSheet given={over.text} title={title} onPaste={pasteInto} onClose={close} />}
      {over?.kind === 'copied' && <CopiedSheet text={over.text} onClose={close} />}
      {over?.kind === 'link' && <LinkSheet address={over.text} onClose={close} />}
      {over?.kind === 'path' && <PathSheet link={over.link} folder={folder} root={Boolean(root)} onOpen={openPath} onClose={close} />}
      {over?.kind === 'commands' && <CommandSheet folder={folder} line={text} setLine={setText} onRun={run} onClose={close} />}
      <EditKeys open={over?.kind === 'keys'} onClose={close} />
      {over?.kind === 'more' && (
        <MoreSheet id={id} root={Boolean(root)} claude={claude} ended={line.phase === 'ended'} title={title} folder={folder} font={font} touch={touch} onFont={setFont}
          onPaste={() => setOver({ kind: 'paste', text: '' })} onFind={() => setOver({ kind: 'find' })} onCommands={() => setOver({ kind: 'commands' })} onKeys={() => setOver({ kind: 'keys' })}
          onCopyScreen={() => void copyText(stage?.screen() ?? '', 'Copied the screen.')} onCode={() => openPath(folder)} onClosed={() => onGone?.()} onClose={close} />
      )}
    </div>
  );
}
