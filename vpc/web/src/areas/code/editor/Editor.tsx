import { EditorView } from '@codemirror/view';
import { useEffect, useLayoutEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import { isPhone } from '../../../core/index.ts';
import type { Typing } from '../types/page.ts';
import type { Desk } from '../work/desk.ts';
import type { OpenFile } from '../work/file.ts';
import { goTo } from './commands.ts';
import css from './editor.module.css';
import { enterAtOnce } from './enter.ts';
import { FindBar } from './FindBar.tsx';
import { showing, wrapping } from './parts.ts';
import { usePinch } from './pinch.ts';

/** Shows one file. The text belongs to the file, so this may come and go: with the tab, with the page, with a tablet that is turned. */
export function Editor({ desk, file, focused, onTyping }: { desk: Desk; file: OpenFile; focused: boolean; onTyping: (typing: Typing) => void }) {
  const host = useRef<HTMLDivElement>(null);
  const { font, spaces } = desk.kept;
  const wrap = desk.kept.wrap ?? isPhone;
  useLayoutEffect(() => {
    const view = new EditorView({ state: file.state, parent: host.current!, scrollTo: file.scroll as never });
    file.view = view;
    const calm = enterAtOnce(host.current!, view);
    return () => {
      calm();
      file.scroll = view.scrollSnapshot();
      file.view = null;
      view.destroy();
    };
  }, [file]);
  useLayoutEffect(() => { file.view!.dispatch({ effects: [wrapping(wrap), showing(spaces)] }); }, [file, wrap, spaces]);
  useLayoutEffect(() => { file.view!.requestMeasure(); }, [file, font]);
  useEffect(() => {
    if (file.place) { goTo(file.view!, file.place); file.place = null; }
    if (focused && !isPhone) file.view!.focus();
  }, [file]);
  usePinch(host, (px, done) => {
    // It stays set afterwards: React would not write it again when he ends at the size at which he began.
    host.current!.style.setProperty('--code-size', `${px}px`);
    if (done) desk.set({ font: px }); else file.view?.requestMeasure();
  });
  const finder = desk.finders.get(file);
  return (
    <>
      <div ref={host} className={css.host} data-sideways data-cut style={font ? { '--code-size': `${font}px` } as React.CSSProperties : undefined}
        onFocus={({ target }) => { if (target.closest('.cm-content')) onTyping('text'); }} onBlur={() => onTyping(null)} />
      {/* React hands the events of a portal to whoever wrote it, not to the box around it on the screen: the bar tells of its fields itself. */}
      {finder && file.view && createPortal(<FindBar key={file.key} view={file.view} moved={desk.moved} onTyping={onTyping} />, finder)}
    </>
  );
}
