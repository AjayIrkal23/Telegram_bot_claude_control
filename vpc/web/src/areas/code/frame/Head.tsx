import { IconChevronDown, IconChevronLeft, IconDots, IconLayoutColumns, IconLayoutSidebar, IconSearch, IconTerminal2 } from '@tabler/icons-react';
import { Button, useSystem } from '../../../core/index.ts';
import { back } from '../../../core/state/nav.ts';
import { FileName } from '../../../core/kit/FileName.tsx';
import { useBell } from '../work/bell.ts';
import type { Work } from '../types/page.ts';
import css from './bars.module.css';
import { useSaid } from './Status.tsx';
import { Tabs } from './Tabs.tsx';

type HeadProps = { work: Work; onSave: () => unknown; onFind: () => void };

/** A difference of another file stands in the place of the text: the head is not about the file underneath, and offers nothing for it. */
const awayIn = ({ diff, desk }: Work): boolean => Boolean(diff && diff.path !== desk.current?.path);

/** On a phone: which file it is and whether it is saved. The name opens everything of the project. */
export function PhoneHead({ work, onSave, onFind }: HeadProps) {
  const { desk, ask, project } = work;
  const { path, root } = useSystem();
  const away = awayIn(work);
  const file = away ? null : desk.current;
  const says = useSaid(desk, file);
  const open = file?.phase === 'open';
  // "Saved" alone says nothing new on a phone; there the folder stands instead.
  const under = says && (says.bad || file!.dirty || file!.saving || !file!.canWrite) ? says.text : file ? path.name(path.folder(file.path)) : away ? 'Changes' : desk.arriving ? 'Opening' : 'No file is open';
  return (
    <header className={css.head}>
      <Button kind="plain" icon={IconChevronLeft} label="Back" onClick={back} />
      <button type="button" className={css.what} aria-label={`${file ? path.name(file.path) : project?.name ?? 'Code'}: files, search and changes`} onClick={() => ask({ kind: 'side' })}>
        <span className={css.which}><b data-cut>{file ? <FileName name={path.name(file.path)} /> : project?.name ?? 'Code'}</b>{file?.root && <span className={css.asRoot}>{root}</span>}<IconChevronDown size={16} stroke={2} aria-hidden="true" /></span>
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
  const away = awayIn(work);
  const open = !away && file?.phase === 'open';
  return (
    <header className={css.head}>
      <Button kind="plain" icon={IconLayoutSidebar} label="Files, search and changes" pressed={room === 'wide' && work.project ? desk.kept.side : undefined} onClick={onSide} />
      <Tabs desk={desk} ask={ask} away={away} onShown={() => work.setDiff(null)} />
      <span className={css.grow} />
      {second && <Button kind="plain" icon={IconLayoutColumns} label="One file again" onClick={desk.endBeside} />}
      {open && <Button kind="plain" icon={IconSearch} label="Find in this file, Ctrl F" onClick={onFind} />}
      {onTerminal && <Button kind="plain" icon={IconTerminal2} label={`${words.terminal}, Ctrl \``} pressed={terminal} onClick={onTerminal} />}
      <Button kind="plain" icon={IconDots} label="More" onClick={() => ask({ kind: 'more' })} />
      {open && <Button kind="primary" disabled={!file.canWrite || (!file.dirty && !file.trouble)} busy={file.saving} onClick={onSave}>Save</Button>}
    </header>
  );
}
