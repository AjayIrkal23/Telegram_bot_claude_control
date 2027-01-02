import { openSearchPanel } from '@codemirror/search';
import { Button, isPhone, KeyRow, useLink, useSystem } from '../../../core/index.ts';
import { KEYS, pressKey } from '../editor/commands.ts';
import { Editor } from '../editor/Editor.tsx';
import text_ from '../editor/editor.module.css';
import { useNoZoom } from '../editor/pinch.ts';
import { unlockNow } from '../hooks/useLock.ts';
import { usePageKeys, useTyping } from '../hooks/usePage.ts';
import { useBell } from '../work/bell.ts';
import type { Desk } from '../work/desk.ts';
import type { OpenFile } from '../work/file.ts';
import { save } from '../work/versions.ts';
import bars from './bars.module.css';
import css from './frame.module.css';
import { stateOf } from './Status.tsx';

/** The lock has come while he was writing (hooks/useLock.ts). His text stays, he can go on, and Save asks for the unlock; everything else of the PC is behind it. */
export function Held({ desk, file }: { desk: Desk; file: OpenFile }) {
  const { path } = useSystem();
  const link = useLink();
  const [typing, setTyping] = useTyping();
  useBell(desk.bell);
  useNoZoom();
  const saveNow = () => save(desk, file);
  usePageKeys((key) => { if (key === 'save') void saveNow(); else if (key === 'find' && file.view) openSearchPanel(file.view); });
  const says = stateOf(desk, file);
  return (
    <div className={css.page} data-covers={(isPhone && typing) || undefined}>
      <div className={css.top} onMouseDown={(event) => { if (typing) event.preventDefault(); }}>
        <header className={bars.head}>
          <div className={`${bars.what} ${bars.alone}`}>
            <span className={bars.which}><b data-cut>{path.name(file.path)}</b></span>
            <small data-cut data-bad={says.bad || undefined} role="status">{says.text}</small>
          </div>
          <Button kind="primary" busy={file.saving} onClick={saveNow}>Save</Button>
        </header>
        {/* The header of the app, where the button for the unlock stands else, may be behind this page. */}
        <div className={text_.trouble}>
          <p>{`${desk.pc} is locked. What you have not saved stays here${file.draft === 'kept' ? ', also as a draft' : ''}.`}</p>
          <div className={text_.answers}><Button onClick={() => { if (link) void unlockNow(link); }}>{`Unlock ${desk.pc}`}</Button></div>
        </div>
      </div>
      <div className={css.panes}><Editor desk={desk} file={file} focused onTyping={setTyping} /></div>
      {isPhone && typing === 'text' && file.view && <KeyRow keys={KEYS} label="Signs" onKey={(id) => { if (file.view) pressKey(file.view, id); }} />}
    </div>
  );
}
