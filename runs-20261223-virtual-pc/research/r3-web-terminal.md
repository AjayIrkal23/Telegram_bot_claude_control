# R3. The terminal in a web view (research of 23 December 2026)

## Answer
Use **xterm.js 6.1.0-beta.340** with a thin phone layer of our own, and let **tmux** on each PC hold the shell.
- The newest stable release, 6.0.0, does not scroll by touch. The beta scrolls, but a tap then opens no keyboard, no link and no mouse click; a short shim repairs that.
- On phones, do not type into xterm's hidden textarea, which has open Android and iOS bugs. Use a command line field by default and a diffed textarea of our own for full-screen programs.
- On computers, only the web app installed from Chrome or Edge (`pc.docketrun.in`) gets every browser shortcut. In a normal tab of those browsers, Telegram Web included, Ctrl+W, Ctrl+T, Ctrl+N and Ctrl+Tab do not reach the page outside full screen.

The client trials ran in headless Chrome 159 with touch emulation. **No real phone and no Telegram client was tried.** "Tried" and "proven" below mean a trial of mine; the rest was read in a source or is marked as my conclusion or choice.

## 1. Packages (copy the `.mjs` files as static files; no build step, no imports between them)

| package, all MIT | pin | gzip | load |
|---|---|---|---|
| `@xterm/xterm` (`lib/xterm.mjs`, `css/xterm.css`) | `6.1.0-beta.340` | 87 KB | always |
| `@xterm/addon-fit` | `0.12.0-beta.336` | 1 KB | always |
| `@xterm/addon-unicode11` | `0.10.0-beta.334` | 4 KB | always; with the default widths two emoji take 2 cells instead of 4 |
| `@xterm/addon-web-links` | `0.13.0-beta.334` | 2 KB | always |
| `@xterm/addon-webgl` | `0.20.0-beta.333` | 69 KB | computers only, in `try`, with `gl.onContextLoss(() => gl.dispose())` |
| addon-search `0.17.0-beta.334`, addon-serialize `0.15.0-beta.334` | | 5, 6 KB | not needed, because tmux holds the history |
| addon-clipboard `0.3.0-beta.338` | | 1 KB | **do not load** (trap 4) |
| addon-image, addon-ligatures, addon-unicode-graphemes | | | leave out (image has Android bug #5343; graphemes calls itself experimental) |

The stable set (core 6.0.0) is of 2025-12-22, the betas of 2026-11-27. VS Code 1.151.1 (2026-12-19) ships the same beta line. Core and addons must be of one generation.

| alternative | size, licence | verdict |
|---|---|---|
| ghostty-web 0.4.0 (2025-12-09) | 317 KB gzip JS+WASM, MIT | No: its only touch handler focuses the input, so no touch scrolling, and there is no search; open issue #243 "Gboard: typed text does not arrive" (2026-12-18). |
| @wterm/dom 0.6.1 (2026-11-28) | about 125 KB gzip, not minified, Apache-2.0 | Second choice: native scroll and IME were fine in the trial and the text is ordinary DOM, but in an alternate screen a swipe sends nothing, so tmux, vim and less do not scroll. A Vercel "Labs experiment". |
| restty 0.3.2 (2026-12-09) | about 800 KB gzip, MIT | No: calls itself early release. |
| hterm | licence not checked | Blink uses it; the npm build `hterm-umdjs` is from 2018. |

## 2. The client

### 2.1 Terminal
```js
await document.fonts.load('14px Mono');                        // xterm measures cells when it opens
const phone = matchMedia('(pointer: coarse)').matches, tg = Telegram.WebApp;
const term = new Terminal({ allowProposedApi: true, fontFamily: 'Mono, monospace', fontSize: phone ? 12 : 14,
  scrollback: 1000, cursorInactiveStyle: 'block', mouseEventsRequireAlt: !phone });
const fit = new FitAddon(); term.loadAddon(fit); term.loadAddon(new Unicode11Addon()); term.unicode.activeVersion = '11';
term.loadAddon(new WebLinksAddon((e, url) => tg.initData ? tg.openLink(url) : window.open(url, '_blank', 'noopener')));
term.open(host);                                               // CSS: #host { touch-action: none }
term.attachCustomKeyEventHandler(e => {                        // copy; return false = xterm ignores the key
  if (e.type === 'keydown' && e.ctrlKey && e.shiftKey && e.code === 'KeyC') { e.preventDefault(); copy(term.getSelection()); return false; }
  return true; });
```
`mouseEventsRequireAlt` (new in 6.1) lets a drag select text on a computer although tmux has the mouse on; the wheel still goes to tmux and Alt+click reaches the program. xterm leaves Ctrl+Shift+V and Shift+Insert to the browser, which pastes; Ctrl+V sends `^V`. `copy(t)` is `navigator.clipboard.writeText(t)`, falling back to a hidden textarea and `document.execCommand('copy')`.

### 2.2 Phone layer
The beta already handles a swipe: the normal screen scrolls, a program with mouse reporting (tmux) gets wheel reports, an alternate screen without mouse gets arrow keys.

**Tap shim** (tried: link taps, clicks in mouse programs and input focus come back, swipes still scroll):
```js
let p = null;
host.addEventListener('touchstart', e => { const t = e.touches[0];
  p = e.touches.length === 1 ? { x: t.clientX, y: t.clientY, at: performance.now() } : null; }, { capture: true, passive: true });
host.addEventListener('touchend', e => { const t = e.changedTouches[0];
  if (!p || performance.now() - p.at > 500 || Math.hypot(t.clientX - p.x, t.clientY - p.y) > 10) return;
  const scr = term.element.querySelector('.xterm-screen');
  const o = { bubbles: true, cancelable: true, composed: true, view: window, clientX: t.clientX, clientY: t.clientY, button: 0 };
  scr.dispatchEvent(new MouseEvent('mousemove', { ...o, buttons: 0 }));
  scr.dispatchEvent(new MouseEvent('mousedown', { ...o, buttons: 1, detail: 1 }));
  scr.dispatchEvent(new MouseEvent('mouseup', { ...o, buttons: 0, detail: 1 }));
  currentInput().focus();                                      // line field, kbd or term; must stay inside this handler
}, { capture: true, passive: true });
```
**Line mode (default).** A visible `<textarea rows=1 autocapitalize=off autocorrect=off autocomplete=off spellcheck=false>`. Send does `term.paste(text); typed('\r')`. Native typing, swipe typing and dictation belong here. iOS Smart Punctuation can change typed quotes even with autocorrect off (a user report, WebKit bug 281058, closed as invalid; not tried), so turn `“ ” ‘ ’ — –` back into ASCII and show the line.

**Keys mode** (vim, htop, password prompts, Tab completion): our hidden textarea `kbd`, compared after each input as noVNC does. In the trial "teh" corrected to "the" sent `teh`, two DEL and `he`; a dropped composition was erased; emoji and Enter were right.
```js
let last = '';
const reset = () => { kbd.value = '_'.repeat(40); kbd.setSelectionRange(40, 40); last = kbd.value; };
kbd.addEventListener('focus', reset);
kbd.addEventListener('input', () => { const now = kbd.value; let i = 0; const n = Math.min(now.length, last.length);
  while (i < n && now[i] === last[i]) i++;
  if (i && /[\uD800-\uDBFF]/.test(last[i - 1])) i--;
  const gone = [...last.slice(i)].length, added = now.slice(i);
  if (gone) typed('\x7f'.repeat(gone));
  if (added) typed(added.replace(/\n/g, '\r'));
  last = now; if (now.length < 8 || now.length > 400) reset(); });
```
`typed(s)` applies a latched Ctrl (`charCodeAt(0) & 31` of the capital letter) or Alt (`'\x1b' + s`) and sends. Keep `term.onData` wired too, for mouse reports and the terminal's replies. Set `term.textarea.inputMode = 'none'` on phones (not tried).

**Key row:** `Esc Tab Ctrl Alt ← ↓ ↑ → | / - ~ PgUp PgDn Home End Paste Select Hide`. Ctrl and Alt latch for one key, a double tap locks them. Arrows follow `term.modes.applicationCursorKeysMode` and repeat on hold. Each button needs `preventDefault()` on `pointerdown` and `mousedown`, or the tap closes the keyboard (tried with and without). `Hide` blurs `kbd` (Telegram iOS removes the keyboard's own Done bar).

**Pinch:** on two fingers set `fontSize = clamp(startSize * distance / startDistance, 8, 24)`, then refit. In the trial the page did not zoom and xterm sent nothing.

**Select, copy, paste:** a long press selects nothing in xterm (tried). A long press or **Select** opens a sheet: `<pre style="user-select:text;-webkit-user-select:text">` filled by the PC from `tmux capture-pane -p -J -t =<id>: -S -5000`, with "Copy all" and a search box. **Paste** opens a field where the user long-presses, pastes and sends, because scripts may not read the clipboard (section 5).

### 2.3 Size and Telegram
```js
tg.ready(); tg.expand(); tg.disableVerticalSwipes?.(); tg.enableClosingConfirmation?.();   // Bot API 7.7+, 6.2+
let timer; const refit = () => { clearTimeout(timer); timer = setTimeout(() => {
  app.style.height = Math.min(visualViewport?.height ?? innerHeight, tg.viewportStableHeight || 1e9) + 'px';
  fit.fit();                                                   // term.onResize sends {t:'resize', cols, rows}
}, 150); };
visualViewport?.addEventListener('resize', refit); addEventListener('resize', refit);
tg.onEvent('viewportChanged', e => e.isStateStable && refit());
```
`app` is a flex column: terminal, line field, key row. Meta: `width=device-width,initial-scale=1,viewport-fit=cover,interactive-widget=resizes-content`. Telegram on iOS and Android shrinks the web view for the keyboard (their sources). Chrome for Android in a tab shrinks only the visual viewport unless the meta says otherwise. iOS Safari should need `visualViewport`, perhaps also `offsetTop` (my conclusion, not tried). In full screen respect `--tg-content-safe-area-inset-top` and `--tg-safe-area-inset-bottom`.

## 3. The PC side (Python, in the long-running agent)
Create: `tmux -u -L vpc -f vpc-tmux.conf new-session -d -s <id> -c <dir> -x <cols> -y <rows> <shell>`
- In `<dir>` replace `#` by `##` and append `/`, as `sessions.py:139-141` does; otherwise a folder name can run a command.
- `<shell>` is `env -i HOME=… USER=… LANG=… PATH=… XDG_RUNTIME_DIR=… TERM=tmux-256color COLORTERM=truecolor $SHELL -l`, built like `sessions.in_login_shell`.

`vpc-tmux.conf` (accepted by tmux 3.6 on mercy, not tried on 3.2a):
```
set -g status off
set -g mouse on
set -g history-limit 50000
set -g prefix None
set -sg escape-time 10
set -g window-size latest
set -as terminal-features ",xterm*:RGB"
set -s set-clipboard on
set -g default-terminal "tmux-256color"
bind -T copy-mode WheelUpPane send -N1 -X scroll-up
bind -T copy-mode WheelDownPane send -N1 -X scroll-down
bind -T copy-mode-vi WheelUpPane send -N1 -X scroll-up
bind -T copy-mode-vi WheelDownPane send -N1 -X scroll-down
```
Without the four bindings one wheel report scrolls 5 lines. Attach one tmux client per connected device:
```python
m, s = os.openpty(); fcntl.ioctl(m, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
subprocess.Popen(["setsid", "--ctty", "tmux", "-u", "-L", "vpc", "attach", "-t", f"={name}"], stdin=s, stdout=s, stderr=s,
                 env=allowed | {"TERM": "xterm-256color", "COLORTERM": "truecolor"}); os.close(s)   # allowed: see trap 7
os.set_blocking(m, False); loop.add_reader(m, on_output)       # os.read(m, 65536); OSError means the client ended
# input: queue it and os.write in parts (large pastes); resize: the same ioctl; device gone: os.close(m)
```
Send output as raw bytes, batched for up to 10 ms or 64 KB; xterm joins UTF-8 that is split across writes (tried). On reconnect call `term.reset()` and attach again: tmux redraws the screen and keeps the history. Search in history: `copy-mode -t =<id>:`, then `send-keys -X -t =<id>: search-backward <text>`.

Root terminal (**not tried**): start and attach with `sudo -A tmux -L vpc-root`, with `-f /dev/null` and `set-option` calls, because a root tmux must not read a file that the user can write.

## 4. Flow control
```js
let done = 0, acked = 0; ws.binaryType = 'arraybuffer';        // reset both counters at each attach
onBytes = u8 => term.write(u8, () => { done += u8.length; if (done - acked >= 16384) send({ t: 'ack', n: acked = done }); });
term.onData(d => sendBytes(new TextEncoder().encode(d)));
term.onBinary(d => sendBytes(Uint8Array.from(d, c => c.charCodeAt(0))));
```
On the PC: when `sent - acked` exceeds 128 KB call `loop.remove_reader(m)`; below 32 KB add it again. The ack step must be smaller than the low mark, and the low mark smaller than the high mark, or the stream stalls. The three numbers are my choice (xterm's guide: high mark under 500 KB; VS Code: 100000, 5000, 5000).
Tried on mercy: with the client not reading for 13 s, `yes` in the pane kept running, the tmux server levelled at 88 MB, Ctrl+C worked within 0.3 s and only 36 KB followed.

## 5. Computers: who keeps which key
Chrome never gives a page in a tab window: Ctrl+W, Ctrl+F4, Ctrl+Shift+W, Alt+F4, Ctrl+T, Ctrl+N, Ctrl+Shift+N, Ctrl+Shift+T, Ctrl+Tab, Ctrl+Shift+Tab, Ctrl+PgUp/PgDn, Ctrl+Q. In an installed app window nothing is reserved. In full screen the page is offered everything except leaving full screen (macOS: only with the toolbar hidden). All from Chromium source.

| | Telegram phone | Telegram Desktop | Telegram Web (frame) | installed web app |
|---|---|---|---|---|
| Ctrl+W and the list above | no such keys | Ctrl+W and Ctrl+F4 are Telegram's "close" (not tried with the page focused) | browser's; full screen should pass them (not tried) | the page's |
| Chrome Keyboard Lock (Alt+Tab, Esc, Super) | no | not checked | no, top level only | Chrome and Edge, in full screen, asks permission |
| script reads the clipboard | do not rely on it | denied on all three systems | not delegated to the frame | with permission |
| script writes the clipboard | expected, not tried | yes (source) | yes (source) | yes, on a gesture |

```js
await el.requestFullscreen({ keyboardLock: 'browser' });       // Safari 26.4+, Firefox 151+; Chrome ignores the option
await navigator.keyboard?.lock?.().catch(() => {});            // Chrome and Edge; hold Esc to leave
```
Inside Telegram call `tg.requestFullscreen()` (Bot API 8.0+) instead.

## 6. What works on which PC
| | mercy (Ubuntu 26.04) | girni (Ubuntu 22.04) |
|---|---|---|
| shell on a PTY through `setsid --ctty`, with job control | proven | proven |
| resize delivers SIGWINCH and the new size | proven | proven |
| an unread PTY stops the producer (4 KB queued, no CPU) | proven | proven |
| Ctrl+C while blocked | proven, 0.02 s | proven, 0.04 s |
| closing the master ends shell and jobs | proven | proven |
| tmux attach, resize, detach, reattach, history, wheel scroll | proven, 3.6 | **not tried**, 3.2a (the permission hook refused the trial) |
| tmux memory bounded while a client stalls | proven | not tried |
| Python of the bot's venv | 3.12 | 3.10, so websockets 16.1.1 at most |

## 7. Traps
1. Stable 6.0.0 has no touch scrolling (#5489); the fixes (#5563, #5685) are only in the betas. wetty 5.1.0 still asks for `^6.0.0`.
2. With the beta a tap fires no `mousedown` or `click`, so without the shim there is no keyboard and no link.
3. xterm's textarea: #6259 (Android WebView drops text before Enter, so a different command runs), #6078 (the typed line is sent again), #6045, #6012, #6284, #6320. All were open on 2026-12-23.
4. The clipboard addon answers OSC 52 read requests, so printed text can pull the user's clipboard into the shell. Use `term.parser.registerOscHandler(52, …)` that ignores `?`, and offer what a program copied as a "Copy" button, because browsers want a gesture.
5. Without `disableVerticalSwipes()` a downward swipe minimises the Mini App.
6. A restart of the agent's service kills the tmux server unless the unit has `KillMode=process`, as `claude-rc-bot.service` has.
7. tmux keeps the environment of whoever started it. Use an allow list (`sessions.py:57`), never the agent's own environment with the bot token.
8. websockets 17 needs Python 3.11; pin `websockets==16.1.1` on both PCs.
9. girni's login is shared, so colleagues can attach to a user-owned tmux socket, root shells inside it included. Keep root shells on the root server and end them after idle time.

## 8. Not possible
- A script cannot read the clipboard in Telegram Desktop, and Telegram Web does not delegate it. `readTextFromClipboard` serves only apps opened from the attachment menu.
- Telegram Web outside full screen cannot receive the reserved shortcuts, and its frame cannot use Chrome's Keyboard Lock.
- Ctrl+Alt+Del and other keys that the client's operating system keeps (my conclusion).
- Native finger selection on the drawn terminal.
- A raw key mode in which autocorrect, swipe typing and dictation are all dependable (my conclusion). Line mode is the answer.

## 9. To install
`websockets==16.1.1` (BSD-3) into the venv that runs the agent, on mercy and girni, for the connection to the relay. The web app gets copies of the files of section 1 and one monospace webfont with box drawing. tmux and `setsid` are already on both PCs.

## 10. What other parts must know
- **Relay:** it passes opaque binary frames of at most 64 KB plus the messages `open, resize, ack, close, exit`, and it must not queue without limit. Flow control runs end to end inside the encryption.
- **Agent:** one long-running service. A dropped phone ends only its tmux client. Ask for the PIN before a root terminal opens and before it is attached again. List and end sessions with `ls` and `kill-session -t =<id>`.
- **Screen part:** reuse the diffed textarea for the phone keyboard. Section 5 applies to remote desktop too. Client clipboard text reaches the PC only through a paste gesture or field. Telegram Desktop is WebView2 on Windows, WebKitGTK on Linux and WKWebView on macOS.
- **Chat and second door:** advise "Install app" for work at a computer.

## 11. How others do it
| product | terminal | keys on a phone | select, zoom | sessions and flow control |
|---|---|---|---|---|
| ttyd 1.7.7 (2024-03-30, repo active 2026-11) | xterm.js | none | xterm's | kills the process on disconnect; PAUSE and RESUME |
| wetty 5.1.0 (2026-12-14) | xterm 6.0.0 | Esc, Ctrl latch, arrows, Tab | xterm's | ack every 256 KB |
| code-server 4.151.0 (2026-12-17) | VS Code, xterm 6.1 beta | docs advise the PWA on iPad and list keyboard and copy faults | xterm's | headless copy on the server, acks |
| Termius (vendor docs) | native | key row, hold and drag for arrows, double tap Tab | handles, pinch | not on that page |
| Blink (GPL-3.0, README) | hterm | SmartKeys with held Ctrl and Alt | pinch | Mosh |
| JuiceSSH (store listings) | native | popup keys | volume keys change the font | called discontinued; its site did not answer |

## 12. Open points
- tmux on girni (3.2a): not tried. The owner's standing note says tests of work on mercy do not run on girni, so ask him first; then run `/tmp/claude-1000/s/913393529009/scratchpad/scripts/tmux_trial.py` (temporary folder, private socket, ends itself) through ssh with the venv Python. The short PTY trial of section 6 did run on girni before that note reached me; its shell and jobs ended with it.
- On real devices: the whole phone layer, `focus()` from `touchend` on iOS, `openLink` from the shim, Ctrl+W and Cmd+W in Telegram Desktop, full-screen keys in Telegram Web, `keyboardLock` inside a frame.
- When xterm 7.0 is released, repeat the touch trial (`scripts/trial_xterm.mjs` in the same folder) and leave the beta.

## Sources (all read 2026-12-23)
- xterm: registry.npmjs.org/@xterm/xterm; github.com/xtermjs/xterm.js issues 5489, 5377, 6259, 6078, 6045, 6012, pulls 5563 (2025-12-31), 5685 (2026-03-11); xtermjs.org/docs/guides/flowcontrol/ (undated)
- Telegram: core.telegram.org/bots/webapps (last change 2026-06-11); telegram.org/js/telegram-web-app.js; telegramdesktop/tdesktop v7.5.4 (2026-12-22) `core/shortcuts.cpp` and its desktop-app/lib_webview 40770b4; Ajaxy/telegram-tt `util/browser/iframe.ts` (2026-12-19); morethanwords/tweb `components/webApp.tsx` (2026-12-18); TelegramMessenger/Telegram-iOS `WebAppController.swift` (2026-12-21); DrKLO/Telegram `BotWebViewSheet.java` (2026-12-08)
- Keys: github.com/chromium/chromium `browser_command_controller.cc` (2026-12-21), `accelerator_table.cc` (2026-12-14); wicg.github.io/keyboard-lock/ (2021-10-06); developer.chrome.com/docs/capabilities/web-apis/keyboard-lock; fullscreen.spec.whatwg.org (2026-12-21); github.com/mdn/browser-compat-data `api/Element.json`
- Phone: developer.chrome.com/blog/viewport-resize-behavior (Chrome 108); bugs.webkit.org/show_bug.cgi?id=281058 (2024-10-08); github.com/novnc/noVNC `app/ui.js` (v1.7.0, 2026-04-28)
- Others: github.com/tsl0922/ttyd; github.com/butlerx/wetty; github.com/coder/code-server `docs/ipad.md` (2026-11-30); microsoft/vscode 1.151.1 `package.json`, `terminal.ts`, `ptyService.ts`; docs.termius.com/terminal/mobile-terminal; github.com/blinksh/blink; github.com/coder/ghostty-web; github.com/vercel-labs/wterm; github.com/wiedymi/restty; pypi.org/project/websockets (16.1.1 of 2026-07-17, 17.4 of 2026-10-30)
