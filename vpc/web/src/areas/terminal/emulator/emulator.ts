import { FitAddon } from '@xterm/addon-fit';
import { Unicode11Addon } from '@xterm/addon-unicode11';
import { WebLinksAddon } from '@xterm/addon-web-links';
import { WebglAddon } from '@xterm/addon-webgl';
import { Terminal, type IBuffer, type ILink } from '@xterm/xterm';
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

type Cells = { x: number; end: number; y: number };

/** The line through row `y` as it was printed, over all the rows that it was broken into, and the cells of each of its characters: 你 and 😀 take two. */
function printed(buffer: IBuffer, y: number): { text: string; at: Cells[] } {
  let row = y - 1;
  while (row > 0 && buffer.getLine(row)?.isWrapped) row -= 1;
  let text = '';
  const at: Cells[] = [];
  do {
    const line = buffer.getLine(row)!;
    const goesOn = Boolean(buffer.getLine(row + 1)?.isWrapped);
    for (let x = 0; x < line.length; x += 1) {
      const cell = line.getCell(x)!;
      const width = cell.getWidth();
      // The second half of a wide letter; and the cell that stays empty where a wide one did not fit at the end of a row.
      if (width === 0 || (goesOn && x === line.length - 1 && !cell.getChars())) continue;
      const chars = cell.getChars() || ' ';
      for (let i = 0; i < chars.length; i += 1) at.push({ x: x + 1, end: x + width, y: row + 1 });
      text += chars;
    }
    row += 1;
  } while (buffer.getLine(row)?.isWrapped);
  return { text, at };
}

/** What a program puts into the clipboard with OSC 52. A program that asks for the clipboard gets no answer: it may be a file from a stranger. */
function copiedBy(data: string): string | null {
  const [, content = ''] = data.split(';');
  if (content === '?' || content.length > COPY_MOST) return null;
  try {
    return new TextDecoder().decode(Uint8Array.from(atob(content), (one) => one.charCodeAt(0)));
  } catch { return null; }
}

/** xterm.js answers what a program asks, and the page would type the answer into the shell: a file of a stranger, shown with cat, can ask. */
function silence({ parser }: Terminal): void {
  for (const id of [{ final: 'c' }, { prefix: '>', final: 'c' }, { final: 'n' }, { prefix: '?', final: 'n' }, { intermediates: '$', final: 'p' },
    { prefix: '?', intermediates: '$', final: 'p' }, { prefix: '>', final: 'q' }, { prefix: '?', final: 'u' }]) parser.registerCsiHandler(id, () => true);
  parser.registerDcsHandler({ intermediates: '$', final: 'q' }, () => true);
  for (const n of [4, 10, 11, 12]) parser.registerOscHandler(n, (data) => data.includes('?'));      // a colour that is set still counts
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

/** The one place that knows xterm.js. It measures its cells when it opens, so the font has to be there before. A face that holds only a few signs
 *  (`styles/fonts.css`) is loaded for one of them: hence ● and ⎿. */
export async function createEmulator({ host, font, touch, windows, full, on }: EmulatorNeed): Promise<Emulator> {
  const family = getComputedStyle(host).getPropertyValue('--term').trim() || 'monospace';
  const fonts = ['400', '700'].map((weight) => document.fonts.load(`${weight} ${font}px ${family}`, 'M─│█●⎿'));
  await Promise.race([Promise.allSettled(fonts), new Promise((done) => { setTimeout(done, FONT_WAIT); })]);

  const measure = measureOf(family);
  const fitting = (px: number) => snug(px, window.devicePixelRatio, measure);
  const term = new Terminal({
    allowProposedApi: true, fontFamily: family, fontSize: fitting(font), lineHeight: 1, letterSpacing: 0, scrollback: 0, theme: readTheme(host),
    showCursorImmediately: true, cursorInactiveStyle: touch ? 'block' : 'outline', mouseEventsRequireAlt: !touch, macOptionIsMeta: true, rescaleOverlappingGlyphs: true,
    minimumContrastRatio: 4.5,          // a program may print white on red, or black on green, which in the light colours nobody can read
    vtExtensions: { colorSchemeQuery: false },     // else a change of the colours is typed into the shell once a program has asked for that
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
      if (!term.buffer.active.getLine(y - 1)) { give(undefined); return; }
      const { text, at } = printed(term.buffer.active, y);
      give(findPaths(text, windows).map((found): ILink => ({
        text: text.slice(found.from, found.to), range: { start: { x: at[found.from].x, y: at[found.from].y }, end: { x: at[found.to - 1].end, y: at[found.to - 1].y } },
        activate: () => { linked = true; on.path(found); },
      })));
    },
  });
  term.parser.registerOscHandler(52, (data) => { const text = copiedBy(data); if (text) on.copied(text); return true; });
  silence(term);
  term.open(host);

  const input = term.textarea!;
  if (touch) input.disabled = true;     // he types into the page's own field; xterm's has open faults with phone keyboards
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
    reset: () => term.write('', () => term.reset()),      // after what it has not drawn yet, or that would come back on the empty screen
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
