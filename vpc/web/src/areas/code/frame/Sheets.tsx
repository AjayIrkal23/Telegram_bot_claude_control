import { selectAll } from '@codemirror/commands';
import { indentUnit } from '@codemirror/language';
import { IconTextDecrease, IconTextIncrease } from '@tabler/icons-react';
import { useState } from 'react';
import { Button, Choice, isPhone, Row, Section, Sheet, toast, Toggle, useSystem } from '../../../core/index.ts';
import { copy, cut, paste } from '../editor/clipboard.ts';
import { goTo, placeIn } from '../editor/commands.ts';
import { FONTS } from '../lib/kept.ts';
import { NAMES } from '../lib/languages.ts';
import type { Work } from '../types/page.ts';
import type { Desk } from '../work/desk.ts';
import type { OpenFile } from '../work/file.ts';
import { save } from '../work/versions.ts';
import css from './frame.module.css';
import { keysOf, unitsFor } from './texts.ts';

/** A tab with something unsaved is closed only after this. */
export function CloseSheet({ desk, file, onClose }: { desk: Desk; file: OpenFile; onClose: () => void }) {
  const { path } = useSystem();
  const name = path.name(file.path);
  const keepIt = async () => {
    onClose();
    if (await save(desk, file)) desk.remove(file);
    else void desk.show(file);                                     // it could not be saved, or he has to look at both versions first
  };
  return (
    <Sheet open onClose={onClose} title={`${name} is not saved`} pc={desk.pc} actions={(
      <>
        <Button kind="primary" autoFocus onClick={keepIt}>Save</Button>
        <Button kind="danger" onClick={() => { desk.remove(file); onClose(); }}>Throw away</Button>
        <Button onClick={onClose}>Cancel</Button>
      </>
    )}>
      <p>What you changed since the last saving is gone when you throw it away.</p>
    </Sheet>
  );
}

export function LineSheet({ file, onClose }: { file: OpenFile; onClose: () => void }) {
  const [text, setText] = useState('');
  const place = placeIn(text.replace('.', ':'));                  // the number keys of a phone have a point and no colon
  const { lines } = file.state.doc;
  return (
    <Sheet open onClose={onClose} title="Go to line">
      <form className={css.line} onSubmit={(event) => { event.preventDefault(); if (!place) return; onClose(); requestAnimationFrame(() => { if (file.view) { goTo(file.view, place); file.view.focus(); } }); }}>
        <input data-autofocus value={text} inputMode="decimal" autoComplete="off" aria-label={`Line, 1 to ${lines}`} placeholder={isPhone ? `1 to ${lines}` : `1 to ${lines}, or 42:7`} onChange={({ target }) => setText(target.value)} />
        <Button submit kind="primary" disabled={!place}>Go</Button>
      </form>
    </Sheet>
  );
}

export function KeysSheet({ onClose }: { onClose: () => void }) {
  const { terminal } = useSystem();
  return (
    <Sheet open onClose={onClose} title="Keys">
      <dl className={css.keyList}>{keysOf(terminal).map(([keys, what]) => <div key={keys}><dt>{what}</dt><dd>{keys}</dd></div>)}</dl>
    </Sheet>
  );
}

/** Everything about the text that is not done every minute. */
export function MoreSheet({ work, onClose }: { work: Work; onClose: () => void }) {
  const { desk, ask, git, setDiff } = work;
  const { current: file, kept } = desk;
  const view = file?.view;
  const then = (what: () => unknown) => () => { onClose(); requestAnimationFrame(() => { void what(); }); };
  const now = () => kept.font ?? (parseFloat(getComputedStyle(view?.dom ?? document.body).fontSize) || 13);
  const size = (step: number) => () => desk.set({ font: Math.min(FONTS.most, Math.max(FONTS.least, Math.round(now()) + step)) });
  const wrap = kept.wrap ?? isPhone;
  const clear = async () => {
    if (!await desk.drafts.clear()) { toast('Nothing was cleared. A file with unsaved text could not be opened.', 'warn', desk.pc); return; }
    toast('Cleared the drafts.');
    onClose();
  };
  return (
    <Sheet open onClose={onClose} title="Editor">
      {view && file && (
        <>
          <div className={css.four}>
            {!view.state.readOnly && <Button onClick={then(() => cut(view))}>Cut</Button>}
            <Button onClick={then(() => copy(view))}>Copy</Button>
            {!view.state.readOnly && <Button onClick={then(() => paste(view))}>Paste</Button>}
            <Button onClick={then(() => { selectAll(view); view.focus(); })}>Select all</Button>
          </div>
          <Section>
            <Row title="Go to line" onClick={() => ask({ kind: 'line' })} />
            {git?.root && !file.root && <Row title="What changed since the last commit" onClick={then(() => setDiff({ path: file.path, base: 'head' }))} />}
            <Choice label="Language" value={file.language} options={NAMES.map((name) => ({ v: name, label: name }))} onChange={(name) => desk.speak(file, name)} />
            <Choice label="Indentation" value={file.state.facet(indentUnit)} options={unitsFor(file.state)} onChange={(unit) => desk.step(file, unit)} />
          </Section>
        </>
      )}
      <Section>
        <Row title="Break long lines" end={<Toggle label="Break long lines" checked={wrap} onChange={(on) => desk.set({ wrap: on })} />} />
        <Row title="Show spaces and tabs" end={<Toggle label="Show spaces and tabs" checked={kept.spaces} onChange={(spaces) => desk.set({ spaces })} />} />
        <Row title="Size of the type" note={kept.font ? `${kept.font} px` : 'As usual'} end={(
          <span className={css.sizes}><Button kind="plain" icon={IconTextDecrease} label="Smaller" onClick={size(-1)} /><Button kind="plain" icon={IconTextIncrease} label="Larger" onClick={size(1)} /></span>
        )} />
        <Row title="Keys" onClick={() => ask({ kind: 'help' })} />
        {!desk.drafts.guest && <Row title="Clear drafts" note="Unsaved text that this device keeps for a crash. What is open stays open." onClick={clear} />}
      </Section>
    </Sheet>
  );
}
