import { IconX } from '@tabler/icons-react';
import { useEffect, useRef } from 'react';
import { useSystem } from '../../../core/index.ts';
import { FileName } from '../../../core/kit/FileName.tsx';
import type { Ask } from '../types/page.ts';
import type { Desk } from '../work/desk.ts';
import type { OpenFile } from '../work/file.ts';
import css from './bars.module.css';

/** A name longer than this does not fit into a tab of the usual width: its tab may take what the row has free. */
const LONG = 28;

export const close = (desk: Desk, file: OpenFile, ask: Ask): void => { if (file.dirty) ask({ kind: 'close', file }); else desk.remove(file); };

/** Two files of one name say in which folder each lies. */
export function namesOf(files: OpenFile[], nameOf: (path: string) => string, folderOf: (path: string) => string): string[] {
  const names = files.map(({ path }) => nameOf(path));
  return names.map((name, i) => (names.indexOf(name) !== names.lastIndexOf(name) ? `${name}, ${nameOf(folderOf(files[i].path))}` : name));
}

/** Drag type of a tab: dropped on the right half of the text it stands beside. */
export const TAB = 'application/x-assist-tab';

/** `onShown`: he has chosen one, and a sheet around the tabs can go. `away`: none of them is in the place of the text, so none stands as chosen. */
export function Tabs({ desk, ask, onShown, away }: { desk: Desk; ask: Ask; onShown?: () => void; away?: boolean }) {
  const { path, root } = useSystem();
  const box = useRef<HTMLDivElement>(null);
  const { files, current, second } = desk;
  const names = namesOf(files, path.name, path.folder);
  // The one beside comes into view first, then the chosen one, which counts where both do not fit. Also when the text is there: Save and Find then take room from this row.
  useEffect(() => {
    for (const mark of ['[data-shown]', '[data-current]']) box.current?.querySelectorAll(mark).forEach((tab) => tab.scrollIntoView({ block: 'nearest', inline: 'nearest' }));
  }, [current?.key, current?.phase, second?.key, files.length]);
  return (
    <div ref={box} className={css.tabs} role="tablist" aria-label="Open files" data-sideways onKeyDown={(event) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
      if (!step || !current) return;
      event.preventDefault();
      const next = files[(files.indexOf(current) + step + files.length) % files.length];
      void desk.show(next);
      requestAnimationFrame(() => box.current?.querySelector<HTMLElement>('[data-current] [role="tab"]')?.focus());
    }}>
      {files.map((file, i) => {
        const name = path.name(file.path);
        return (
          <span key={file.key} role="presentation" className={css.tab} data-current={(!away && file === current) || undefined} data-shown={(!away && (file === desk.active || file === second)) || undefined}
            data-long={name.length > LONG || undefined}>
            <button type="button" role="tab" aria-selected={!away && file === current} tabIndex={file === current ? 0 : -1} title={file.path} draggable={!file.root}
              onDragStart={(event) => { event.dataTransfer.setData(TAB, file.path); event.dataTransfer.effectAllowed = 'move'; }}
              onClick={() => { void desk.show(file); onShown?.(); }} onAuxClick={(event) => { if (event.button === 1) close(desk, file, ask); }}>
              <span className={css.label} data-cut><FileName name={name} after={names[i].slice(name.length)} /></span>
              {file.root && <span className={css.asRoot}>{root}</span>}
              {file.dirty && <span className={css.dot} role="img" aria-label="not saved" />}
            </button>
            <button type="button" tabIndex={-1} className={css.shut} aria-label={`Close ${names[i]}`} onClick={() => close(desk, file, ask)}><IconX size={16} stroke={1.8} aria-hidden="true" /></button>
          </span>
        );
      })}
    </div>
  );
}
