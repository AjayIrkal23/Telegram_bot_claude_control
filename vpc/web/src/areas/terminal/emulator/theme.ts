import type { ITheme } from '@xterm/xterm';

/** The colours of a terminal are the designer's: `--term-<name>` in `styles/tokens.css`. One that is not there is xterm's own, white on black, which is
 *  also what the PC tells programs that ask (`common/ptybridge.py`). */
const NAMES = {
  ground: 'background', text: 'foreground', cursor: 'cursor', 'cursor-text': 'cursorAccent', select: 'selectionBackground', black: 'black', red: 'red',
  green: 'green', yellow: 'yellow', blue: 'blue', magenta: 'magenta', cyan: 'cyan', white: 'white', 'bright-black': 'brightBlack', 'bright-red': 'brightRed',
  'bright-green': 'brightGreen', 'bright-yellow': 'brightYellow', 'bright-blue': 'brightBlue', 'bright-magenta': 'brightMagenta', 'bright-cyan': 'brightCyan',
  'bright-white': 'brightWhite',
} as const satisfies Record<string, keyof ITheme>;

export function readTheme(element: HTMLElement): ITheme {
  const style = getComputedStyle(element);
  return Object.fromEntries(Object.entries(NAMES).flatMap(([name, key]) => {
    const color = style.getPropertyValue(`--term-${name}`).trim();
    return color ? [[key, color]] : [];
  }));
}
