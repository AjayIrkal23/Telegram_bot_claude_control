import { IconPencil, IconTrash } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { Button, Empty, isPhone, Row, Section, Segmented, Sheet, usePc, useSession, useSystem } from '../../../core/index.ts';
import { useCommands } from '../lib/kept.ts';
import { useFolders } from '../list/folders.tsx';
import type { Command } from '../types/term.ts';
import css from './commands.module.css';
import { EVERYWHERE, lastTyped, placeFor, projectOf, withCommand } from './commands.ts';

export type CommandSheetProps = {
  folder: string;
  /** What stands in the line now. A tap on a command puts it there, a second one runs it. */
  line: string; setLine: (text: string) => void; onRun: (text: string) => void; onClose: () => void;
};
type Where = 'here' | 'everywhere';

/** Commands that he has saved, for this project and for everywhere, and below them the last ones that he typed. */
export function CommandSheet({ folder, line, setLine, onRun, onClose }: CommandSheetProps) {
  const pc = usePc();
  const { unlocked } = useSession();
  const { path } = useSystem();
  const [project, setProject] = useState(folder);
  const [place, setPlace] = useState<string | null>(null);
  const [where, setWhere] = useState<Where>('here');
  const [edited, setEdited] = useState<{ name: string; text: string; before?: Command } | null>(null);
  const [wrong, setWrong] = useState('');
  const { folders, error: unread } = useFolders();
  useEffect(() => {
    if (!folders && !unread) return undefined;
    let over = false;
    const found = folders ? projectOf(folder, folders, path) : folder;
    void placeFor(found).then((key) => { if (!over) { setProject(found); setPlace(key); } });
    return () => { over = true; };
  }, [folders, unread, folder]);
  const [commands, save] = useCommands(where === 'here' ? place : EVERYWHERE);

  const tap = (text: string) => {
    if (text !== line) { setLine(text); return; }
    onRun(text);
    onClose();
  };
  const store = async () => {
    const next = withCommand(commands, edited!, edited!.before);
    if (typeof next === 'string') { setWrong(next); return; }
    await save(next);
    setEdited(null);
  };
  const row = (command: Command, own: boolean) => (
    <Row key={`${command.name}\n${command.text}`} mono={!own} title={command.name} note={line === command.text ? `${isPhone ? 'Tap' : 'Click'} again to run it` : own && command.name !== command.text ? command.text : undefined}
      selected={line === command.text} onClick={() => tap(command.text)} end={own && (
        <>
          <Button kind="plain" icon={IconPencil} label={`Change ${command.name}`} onClick={() => { setWrong(''); setEdited({ ...command, before: command }); }} />
          <Button kind="plain" icon={IconTrash} label={`Delete ${command.name}`} onClick={() => save(commands.filter((one) => one !== command))} />
        </>
      )} />
  );
  const typed = unlocked ? lastTyped(pc.name) : [];
  const named = unlocked ? path.name(project) : 'this folder';        // `project` is still the one of before the lock
  // The line lies behind this sheet: where no row shows it, the foot says what "Run" sends.
  const behind = unlocked && line.trim() !== '' && !typed.includes(line) && !commands.some(({ name, text }) => text === line && name === line);
  return (
    <Sheet open onClose={onClose} title="Commands" pc={pc.name} actions={edited ? undefined : (
      <>
        {behind && <p className={css.will}>Run sends <code>{line}</code></p>}
        <Button onClick={() => { setWrong(''); setEdited({ name: '', text: line }); }}>Save one</Button>
        <Button kind="primary" disabled={!line.trim()} onClick={() => { onRun(line); onClose(); }}>Run</Button>
      </>
    )}>
      <Segmented<Where> label="Where" value={where} onChange={(next) => { setWhere(next); setEdited(null); }}
        options={[{ v: 'here', label: <span className={css.name} data-cut title={unlocked ? project : undefined}>{unlocked ? named : 'This folder'}</span> }, { v: 'everywhere', label: 'Everywhere' }]} />
      {unread && where === 'here' && <p role="alert" className={css.unread}>The projects of {pc.name} could not be read, so these are the commands of this folder alone.</p>}
      {edited ? (
        <form className={css.form} onSubmit={(event) => { event.preventDefault(); void store().catch(() => {}); }}>
          <label>Command<textarea rows={3} value={edited.text} data-autofocus onChange={(event) => setEdited({ ...edited, text: event.target.value })} autoCapitalize="off" autoComplete="off"
            autoCorrect="off" spellCheck={false} /></label>
          <label>Name<input value={edited.name} onChange={(event) => setEdited({ ...edited, name: event.target.value })} placeholder="The command itself" maxLength={60} autoComplete="off" /></label>
          <p>Kept as plain text on {pc.name}. No passwords here.</p>
          {wrong && <p role="alert" className={css.wrong}>{wrong}</p>}
          <div className={css.buttons}><Button onClick={() => setEdited(null)}>Cancel</Button><Button submit kind="primary">Save</Button></div>
        </form>
      ) : (
        <div className={css.lists}>
          {commands.length ? <Section>{commands.map((command) => row(command, true))}</Section>
            : <Empty text={where === 'here' ? `No commands saved for ${named}.` : 'No commands saved.'} />}
          {typed.length > 0 && <Section title="Typed last" note="Until you close the page">{typed.map((text) => row({ name: text, text }, false))}</Section>}
        </div>
      )}
    </Sheet>
  );
}
