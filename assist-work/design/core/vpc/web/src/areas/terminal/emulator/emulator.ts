import { FitAddon } from '@xterm/addon-fit';
import { Unicode11Addon } from '@xterm/addon-unicode11';
import { WebLinksAddon } from '@xterm/addon-web-links';
import { WebglAddon } from '@xterm/addon-webgl';
import { Terminal, type IBufferLine, type ILink } from '@xterm/xterm';
// The core brings the letters; frames, blocks and other scripts are in further files of the same font, fetched when they are needed.
import '@fontsource/cascadia-mono/400.css';
import '@fontsource/cascadia-mono/700.css';
import '@xterm/xterm/css/xterm.css';
import { NEW_LINE } from '../input/typing.ts';
import { findPaths } from '../paths/paths.ts';
import type { Emulator, EmulatorNeed } from '../types/term.ts';
import { measureOf, snug } from './snug.ts';
import { readTheme } from './theme.ts';
import { bindTouch } from './touch.ts';

const FONT_WAIT = 1500;
const SETTLED = 120;
const COPY_MOST = 1_000_000;
const bytes = new TextEncoder();

/** The text of a row, and in which column each of its characters stands: 你 and 😀 take two. */
function columns(line: IBufferLine): { text: string; at: number[] } {
  let text = '';
  const at: number[] = [];
  for (let x = 0; x < line.length; x += 1) {
    const cell = line.getCell(x)!;
    if (cell.getWidth() === 0) continue;
    const chars = cell.getChars() || ' ';
    for (let i = 0; i < chars.length; i += 1) at.push(x + 1);
    text += chars;
  }
  return { text, at: [...at, line.length + 1] };
}

/** What a program puts into the clipboard with OSC 52. A program that asks for the clipboard gets no answer: it may be a file from a stranger. */
function copiedBy(data: string): string | null {
  const [, content = ''] = data.split(';');
  if (content === '?' || content.length > COPY_MOST) return null;
  try {
    return new TextDecoder().decode(Uint8Array.from(atob(content), (one) => one.charCodeAt(0)));
  } catch { return null; }
}

/** Drawing by the graphics card. Without it xterm goes on by itself: slower, and right. */
function quick(term: Terminal, host: HTMLElement): void {
  const gl = new WebglAddon();
  let on = true;
  const stop = () => { if (on) { on = false; gl.dispose(); } };
  gl.onContextLoss(stop);
  term.loadAddon(gl);
  // The browser tells it how many pixels it has. When that number is wrong (seen with an emulated density) the picture stays black.
  const look = () => {
    const canvas = host.querySelector<HTMLCanvasElement>('.xterm-screen canvas:not(.xterm-link-layer)');
    if (canvas?.clientWidth && Math.abs(canvas.width - canvas.clientWidth * window.devicePixelRatio) > 2) stop();
  };
  let timer = window.setTimeout(look, SETTLED);
  term.onResize(() => { clearTimeout(timer); timer = window.setTimeout(look, SETTLED); });
}

/** The one place that knows xterm.js. It measures its cells when it opens, so the font has to be there before. */
export async function createEmulator({ host, font, touch, windows, full, on }: EmulatorNeed): Promise<Emulator> {
  const family = getComputedStyle(host).getPropertyValue('--term').trim() || 'monospace';
  const fonts = ['400', '700'].map((weight) => document.fonts.load(`${weight} ${font}px ${family}`, 'M─│█'));
  await Promise.race([Promise.allSettled(fonts), new Promise((done) => { setTimeout(done, FONT_WAIT); })]);

  const measure = measureOf(family);
  const fitting = (px: number) => snug(px, window.devicePixelRatio, measure);
  const term = new Terminal({
    allowProposedApi: true, fontFamily: family, fontSize: fitting(font), lineHeight: 1, letterSpacing: 0, scrollback: 0, theme: readTheme(host),
    showCursorImmediately: true, cursorInactiveStyle: touch ? 'block' : 'outline', mouseEventsRequireAlt: !touch, macOptionIsMeta: true, rescaleOverlappingGlyphs: true,
    linkHandler: { activate: (_, address) => on.link(address) },
  });
  const fit = new FitAddon();
  term.loadAddon(fit);
  term.loadAddon(new Unicode11Addon());
  term.unicode.activeVersion = '11';
  let linked = false;                   // the last tap was on a link: no keyboard opens for it
  term.loadAddon(new WebLinksAddon((_, address) => { linked = true; on.link(address); }));
  term.registerLinkProvider({
    provideLinks(y, give) {
      const line = term.buffer.active.getLine(y - 1);
      if (!line) { give(undefined); return; }
      const { text, at } = columns(line);
      give(findPaths(text, windows).map((found): ILink => ({
        text: text.slice(found.from, found.to), range: { start: { x: at[found.from], y }, end: { x: at[found.to] - 1, y } },
        activate: () => { linked = true; on.path(found); },
      })));
    },
  });
  term.parser.registerOscHandler(52, (data) => { const text = copiedBy(data); if (text) on.copied(text); return true; });
  term.open(host);

  const input = term.textarea!;
  if (touch) input.inputMode = 'none';  // he types into the page's own field; xterm's has open faults with phone keyboards
  else {
    try { quick(term, host); } catch { /* no WebGL here */ }
  }

  const wantsMouse = () => term.modes.mouseTrackingMode !== 'none';
  term.attachCustomKeyEventHandler((event) => {
    if (event.type !== 'keydown') return true;
    if (on.own(event)) { event.preventDefault(); return false; }
    if (event.key === 'Enter' && event.shiftKey && !event.ctrlKey && !event.altKey && !event.metaKey) {
      event.preventDefault();
      on.data(bytes.encode(NEW_LINE));  // tmux makes a plain Enter of a Shift+Enter of its own
      return false;
    }
    // These two paste, and the browser does that itself.
    return !((event.ctrlKey && event.shiftKey && event.code === 'KeyV') || (event.shiftKey && event.key === 'Insert'));
  });
  term.attachCustomWheelEventHandler((event) => {
    if (wantsMouse() || full()) return true;
    event.preventDefault();
    if (event.deltaY < 0) on.back();
    return false;
  });
  const paste = (event: ClipboardEvent) => {
    event.preventDefault();
    event.stopPropagation();
    on.pasted(event.clipboardData?.getData('text/plain') ?? '');
  };
  host.addEventListener('paste', paste, true);
  term.onData((text) => on.data(bytes.encode(text)));
  term.onBinary((text) => on.data(Uint8Array.from(text, (one) => one.charCodeAt(0))));
  term.onResize(({ cols, rows }) => on.size(cols, rows));

  const unbind = touch ? bindTouch(host, () => !wantsMouse() && !full(), {
    tap(clientX, clientY) {
      linked = false;
      const at = { bubbles: true, cancelable: true, composed: true, view: window, clientX, clientY, button: 0 };
      const screen = term.element!.querySelector('.xterm-screen')!;
      screen.dispatchEvent(new MouseEvent('mousemove', at));
      screen.dispatchEvent(new MouseEvent('mousedown', { ...at, buttons: 1, detail: 1 }));
      screen.dispatchEvent(new MouseEvent('mouseup', { ...at, detail: 1 }));
      if (!linked) on.tap();
    },
    hold: on.hold, pinch: on.pinch, back: on.back,
  }) : () => {};
  const looks = new MutationObserver(() => { term.options.theme = readTheme(host); });
  looks.observe(document.documentElement, { attributeFilter: ['data-theme'] });

  const size = () => ({ cols: term.cols, rows: term.rows });
  return {
    write: (data, drawn) => term.write(data, drawn),
    reset: () => term.reset(),
    fit() {
      if (!host.clientWidth || !host.clientHeight) return null;
      fit.fit();
      return size();
    },
    size,
    font(px) { term.options.fontSize = fitting(px); },
    focus: () => term.focus(),
    blur: () => term.blur(),
    paste: (text) => term.paste(text),
    selection: () => term.getSelection(),
    screen() {
      const { active } = term.buffer;
      return Array.from({ length: term.rows }, (_, y) => active.getLine(active.viewportY + y)?.translateToString(true) ?? '').join('\n').trimEnd();
    },
    get mouse() { return wantsMouse(); },
    get arrows() { return term.modes.applicationCursorKeysMode; },
    dispose() {
      looks.disconnect();
      unbind();
      host.removeEventListener('paste', paste, true);
      term.dispose();
    },
  };
}
