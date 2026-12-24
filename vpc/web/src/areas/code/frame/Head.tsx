import { IconChevronDown, IconChevronLeft, IconDots, IconLayoutColumns, IconLayoutSidebar, IconSearch, IconTerminal2 } from '@tabler/icons-react';
import { Button, useSystem } from '../../../core/index.ts';
import { back } from '../../../core/state/nav.ts';
import { useBell } from '../work/bell.ts';
import type { Work } from '../types/page.ts';
import css from './bars.module.css';
import { stateOf } from './Status.tsx';
import { Tabs } from './Tabs.tsx';

type HeadProps = { work: Work; onSave: () => unknown; onFind: () => void };

/** On a phone: which file it is and whether it is saved. The name opens everything of the project. */
export function PhoneHead({ work, onSave, onFind }: HeadProps) {
  const { desk, ask, project } = work;
  const { path, root } = useSystem();
  const { current: file } = desk;
  const says = file?.phase === 'open' ? stateOf(desk, file) : null;
  const open = file?.phase === 'open';
  // "Saved" alone says nothing new on a phone; there the folder stands instead.
  const under = says && (says.bad || file!.dirty || file!.saving || !file!.canWrite) ? says.text : file ? path.name(path.folder(file.path)) : 'No file is open';
  return (
    <header className={css.head}>
      <Button kind="plain" icon={IconChevronLeft} label="Back" onClick={back} />
      <button type="button" className={css.what} aria-label={`${file ? path.name(file.path) : project?.name ?? 'Code'}: files, search and changes`} onClick={() => ask({ kind: 'side' })}>
        <span className={css.which}><b data-cut>{file ? path.name(file.path) : project?.name ?? 'Code'}</b>{file?.root && <span className={css.asRoot}>{root}</span>}<IconChevronDown size={16} stroke={2} aria-hidden="true" /></span>
        <small data-cut data-bad={says?.bad || undefined} role="status">{under}</small>
      </button>
      {open && <Button kind="plain" icon={IconSearch} label="Find in this file" onClick={onFind} />}
      <Button kind="plain" icon={IconDots} label="More" onClick={() => ask({ kind: 'more' })} />
      {open && <Button kind="primary" disabled={!file.canWrite || (!file.dirty && !file.trouble)} busy={file.saving} onClick={onSave}>Save</Button>}
    </header>
  );
}

/** On a computer: the open files, and at the end what belongs to the page. */
export function WideHead({ work, onSave, onFind, onSide, onTerminal, terminal }: HeadProps & { onSide: () => void; onTerminal: (() => void) | null; terminal: boolean }) {
  const { desk, ask, room } = work;
  const words = useSystem();
  const { current: file, second } = desk;
  useBell(desk.bell);
  const open = file?.phase === 'open';
  return (
    <header className={css.head}>
      <Button kind="plain" icon={IconLayoutSidebar} label="Files, search and changes" pressed={room === 'wide' ? desk.kept.side : undefined} onClick={onSide} />
      <Tabs desk={desk} ask={ask} />
      <span className={css.grow} />
      {second && <Button kind="plain" icon={IconLayoutColumns} label="One file again" onClick={desk.endBeside} />}
      {open && <Button kind="plain" icon={IconSearch} label="Find in this file, Ctrl F" onClick={onFind} />}
      {onTerminal && <Button kind="plain" icon={IconTerminal2} label={`${words.terminal}, Ctrl \``} pressed={terminal} onClick={onTerminal} />}
      <Button kind="plain" icon={IconDots} label="More" onClick={() => ask({ kind: 'more' })} />
      {open && <Button kind="primary" disabled={!file.canWrite || (!file.dirty && !file.trouble)} busy={file.saving} onClick={onSave}>Save</Button>}
    </header>
  );
}
