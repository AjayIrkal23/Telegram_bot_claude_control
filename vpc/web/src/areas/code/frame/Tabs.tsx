import { IconX } from '@tabler/icons-react';
import { useEffect, useRef } from 'react';
import { useSystem } from '../../../core/index.ts';
import type { Ask } from '../types/page.ts';
import type { Desk } from '../work/desk.ts';
import type { OpenFile } from '../work/file.ts';
import css from './bars.module.css';

export const close = (desk: Desk, file: OpenFile, ask: Ask): void => { if (file.dirty) ask({ kind: 'close', file }); else desk.remove(file); };

/** Two files of one name say in which folder each lies. */
export function namesOf(files: OpenFile[], nameOf: (path: string) => string, folderOf: (path: string) => string): string[] {
  const names = files.map(({ path }) => nameOf(path));
  return names.map((name, i) => (names.indexOf(name) !== names.lastIndexOf(name) ? `${name}, ${nameOf(folderOf(files[i].path))}` : name));
}

/** Drag type of a tab: dropped on the right half of the text it stands beside. */
export const TAB = 'application/x-assist-tab';

/** `onShown`: he has chosen one, and a sheet around the tabs can go. */
export function Tabs({ desk, ask, onShown }: { desk: Desk; ask: Ask; onShown?: () => void }) {
  const { path, root } = useSystem();
  const box = useRef<HTMLDivElement>(null);
  const { files, current } = desk;
  const names = namesOf(files, path.name, path.folder);
  useEffect(() => { box.current?.querySelector('[data-current]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' }); }, [current?.key, files.length]);
  return (
    <div ref={box} className={css.tabs} role="tablist" aria-label="Open files" data-sideways onKeyDown={(event) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
      if (!step || !current) return;
      event.preventDefault();
      const next = files[(files.indexOf(current) + step + files.length) % files.length];
      void desk.show(next);
      requestAnimationFrame(() => box.current?.querySelector<HTMLElement>('[data-current] [role="tab"]')?.focus());
    }}>
      {files.map((file, i) => (
        <span key={file.key} role="presentation" className={css.tab} data-current={file === current || undefined} data-shown={file === desk.active || file === desk.second || undefined}>
          <button type="button" role="tab" aria-selected={file === current} tabIndex={file === current ? 0 : -1} title={file.path} draggable={!file.root}
            onDragStart={(event) => { event.dataTransfer.setData(TAB, file.path); event.dataTransfer.effectAllowed = 'move'; }}
            onClick={() => { void desk.show(file); onShown?.(); }} onAuxClick={(event) => { if (event.button === 1) close(desk, file, ask); }}>
            <span className={css.label} data-cut>{names[i]}</span>
            {file.root && <span className={css.asRoot}>{root}</span>}
            {file.dirty && <span className={css.dot} role="img" aria-label="not saved" />}
          </button>
          <button type="button" tabIndex={-1} className={css.shut} aria-label={`Close ${names[i]}`} onClick={() => close(desk, file, ask)}><IconX size={16} stroke={1.8} aria-hidden="true" /></button>
        </span>
      ))}
    </div>
  );
}
