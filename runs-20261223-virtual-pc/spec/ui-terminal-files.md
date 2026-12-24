# Terminal and files

Part of [SPEC.md](SPEC.md). Package "terminal and files" (the root side of both lives in the root-verbs package). Contracts:
[contracts.md](contracts.md) 10.3, 10.4, 13, 15, 18. Background with trial code: `/home/mercy/.claude/runs/20261223-virtual-pc/study/a3-terminal.md`,
`study/a3-trials/{terminals.py,bridge.py,term.tmux.conf}`, `research/r3-web-terminal.md`, `study/a8-files-apps.md`.

## 1. Terminal tab

```
(M) mercy  ‹ Terminals                                     [+]
● build            zsh · ~/CODE_FILES/face_detect · running 12 min
○ root: journalctl  root · /var/log · idle 2 h
[ New terminal ]  [ As root ]
```
New: **folder** (recent, project folders, home, or type a path), **as** user or root (root asks the unlock and is marked with a striped
danger edge), title. Several terminals at once (at most 8 per PC); they keep running when the app closes, reappear on the next opening and
can be seen from phone and computer together.

The word "Terminal", "As root", the mark "root" and the paths come from `useSystem` (contracts 24), never from this tab: on a Windows PC it will say PowerShell and "As administrator".

**A place to work, on the computer** (from 960 px): the terminals are **tabs** above the picture (name, a dot while something runs, a mark when something was printed since he looked), the list folds away. **Two side by side or one above the other**
([Split], the edge can be dragged and stays where it is), also one of mercy and one of girni, each with its own frame. Keys that the app keeps for itself: `Ctrl ⇧ ←/→` the next tab, `Ctrl ⇧ E` split, `Ctrl ⇧ F` find, `Ctrl ⇧ C/V` copy and
paste, `` Ctrl ` `` the editor (P20); everything else goes to the PC. The tabs and the split come back at the next opening.

Terminal view:

```
[‹] build · mercy        [history][⋯]     ⋯: rename, paste, copy screen, font size, close
│ xterm.js                                         │
[ type a command here…                      ] [Send]     line mode (default on phones)
[Esc][Tab][⇧Tab][Ctrl][Alt][←↓↑→][⏎ line][Paste][Commands] ‹swipe› [|][/][-][~][PgUp][PgDn][Home][End][Select][Hide]
```

- **Line mode** (phone default): a textarea with autocorrect off; Send does `term.paste(text)` then Enter. iOS smart punctuation is turned back
  into ASCII and shown before sending.
- **Keys mode** (vim, htop, passwords, Tab): an own hidden textarea compared after each input (as noVNC does): send DEL for removed
  characters, then the added ones. Latched Ctrl sends `code & 31`, Alt sends `ESC + key`.
- **Select** or a long press: a sheet with the history as selectable text ("Copy all", search). **Paste**: a field; more than one line asks.
- Pinch sets the font size 8-24. `disableVerticalSwipes()`. Computers: Ctrl+Shift+C copies, Ctrl+Shift+V / Shift+Insert paste, `mouseEventsRequireAlt`.
- **History** view: `term.history` (colour codes off), copy; a wheel or swipe opens it when the program has not asked for the mouse
  and is not on the alternate screen. **Find** in it: count, next and previous, case, the found line marked and in view (10,000 lines; the rows are drawn only where he looks).
- **From prompt to prompt** in the history ([↑ command] [↓ command], `Ctrl ⇧ ↑/↓`): the page finds them itself in the text of `term.history`, so nothing is changed in his shell's files, no PC needs a newer tmux, and it works for root too. While a shell waits (`command` of the topic `terms` is one of
  `zsh bash sh dash fish`), the last line that is not empty is the prompt. Its mark is the first of `❯ ➜ λ $ # % >` that a space follows, or that ends the line; what stands before it up to the first space, colon or `/` must be the same in the other lines (`❯ npm test`,
  `mercy@mercy:/usr$ ls`). Tried on 23 December on what his zsh (starship, two lines) and bash really printed, and on samples of two others. Fewer than two such lines, or a program that is running: the buttons are grey, "No prompts to jump to".
- **The key row** is his: hold a key to move it, put it on the second page or take it away, add one from a list (F1 to F12, `^C`, `^D`, `^Z`, `^L`, `^R` and own texts); [Back to the first order]. Kept for all his devices (`prefs` `term.keys`).
- **Saved commands** ([Commands]): per project folder and for everywhere, with a name; a tap puts one into the line, a second tap runs it; the last twenty typed in line mode stand below them until the page is closed, and are kept nowhere. The saved ones are kept on the PC (`prefs` `term.cmd.<first 10 hex of the SHA-256 of the
  folder>`, `term.cmd.all`), at most 40 and 4,000 characters a folder. The sheet says under the field: "Kept as plain text on mercy. No passwords here."
- **Paths in the output** are links (`name:line:column`): the whole path is shown first, then [Open in the editor] (`[pc, 'files', 'code', path, line]`, P20; grey while no area `code` is loaded) or [Show in Files]. A path that does not begin at the top counts from the terminal's folder; the page asks `files.stat` before it offers anything. The same button in the bar, [Code], opens the
  folder that the terminal is in.
- **Claude Code has to look and feel right in it**, because he works in it all day: true colour (inside tmux it uses 256 colours unless `CLAUDE_CODE_TMUX_TRUECOLOR` is set, so the terminals of the app add `CLAUDE_CODE_TMUX_TRUECOLOR=1` to the environment of `login_env()`), box lines without gaps (line height 1.0, no letter
  spacing), Shift+Tab (`ESC [ Z`), Esc, and a new line in its input by `⏎ line` and by Shift+Enter on the computer: both send `ESC CR`, because tmux turns a Shift+Enter of its own into a plain Enter and would send the text off. A paste of many lines arrives as one
  (`tmux paste-buffer -p`) and sends nothing by itself, its question boxes work with the arrow keys, its full-screen mode gets wheel and swipe as it asks for the mouse, and a turn of the phone draws it anew without leftovers. Tried with tmux 3.6 on 23 December:
  `ESC CR`, `ESC [ Z` and the marks of a paste arrive unchanged. Seen with a recorded screen of Claude Code and with a fake program that asks the
  same questions; the real one with him.
- Ended terminals stay readable with their exit status until closed (status 0 closes by itself). Closing asks; "also stop what it started".

xterm.js `6.1.0-beta.340` with addons fit `0.12.0-beta.336`, unicode11 `0.10.0-beta.334` (activated), web-links `0.13.0-beta.334`, webgl
`0.20.0-beta.333` (computers only, dispose on context loss), from npm, pinned exactly; font Cascadia Mono (load before `open`); no
clipboard and no attach addon; OSC 52 handler ignores `?` and offers a Copy button for writes; own link handler shows the address first.
Phone tap shim (the beta gives no click on tap): on `touchend` without movement dispatch `mousemove`, `mousedown`, `mouseup` on
`.xterm-screen` and focus the current input inside the handler.

### PC side

- User terminals: tmux server `tmux -u -L vpc-term -f <vpc/common/term.tmux.conf>` started once in its own scope (`systemd-run --user --scope
  --collect --unit=vpc-term-server`); one session per terminal id `t<8 hex>`; the shell in its own scope:
  `exec env -i <login env> systemd-run --user --scope --collect --quiet --unit=vpcterm-<id> [-p OOMPolicy=continue] -- $SHELL -l`
  (`OOMPolicy` only with systemd ≥ 253, so not girni). `<login env>` is the environment of `sessions.in_login_shell` (move that part of
  `sessions.py` into a function `login_env()` used by both, without changing what it produces); on girni add `DISPLAY` and `XAUTHORITY`. Never
  the agent's environment. `-c <folder>` with `#` doubled and a trailing `/`; check `os.access(folder, X_OK)` first. `@meta` (base64 JSON:
  title, folder, root, created) on the session.
- Config (in the shared code, one file for user and root): `status off`, `prefix None`, `prefix2 None`, `unbind -a` for the prefix, root,
  copy-mode and copy-mode-vi tables, `mouse off`, `history-limit 10000`, `escape-time 10`, `window-size latest`, `default-terminal
  tmux-256color`, `terminal-features xterm-256color:RGB`, `focus-events on`, `set-clipboard off`, `detach-on-destroy on`, `exit-empty off`,
  `default-shell /bin/sh`; `remain-on-exit on` per session.
- Viewer: `vpc/common/ptybridge.py` (contracts 18): `tmux attach` in a pty with `setsid --ctty`; answers `ESC[c`, `ESC[>c`, `ESC[>q`,
  OSC 10/11 queries once and strips them with `ESC[?996n`, `ESC[14t`, `ESC[18t`.
- Root terminals (root-verbs package): the same on `-S /run/vpc/term.sock` owned by root with the root-owned copy of the config in `/opt/vpc`,
  pane `systemd-run --scope … -- env -i HOME=/root … /bin/bash -l` after `cd` inside; closing stops the scope (else `setsid` children live on).
- Idle: close only when there is no viewer, the scope holds only the shell and nothing was typed or printed: user 24 h, root 30 min.
- Restart of the agent or of vpc-root: terminals stay (own scopes, and `/run/vpc` is kept); rediscover with `list-panes` and `@meta`. A reboot
  ends them; the app offers their folders.

## 2. Files tab

```
(M) mercy  Files                                   [search] [⋯]
Places: Home · CODE_FILES · Downloads · Trash · Drives · / (as root)          from the PC: `files.places`
~/Downloads ›                               sort: name ▾  hidden ○
📄 report.pdf            2.1 MB   today 10:12
📁 photos                —        yesterday
[ + New folder ]  [ Upload ]
```
(Icons are Tabler icons, not emoji.) Row tap: folder opens; file → preview sheet (image, PDF pages, video still, text first or last 256 KB) with
actions **Download**, **Edit** (text), **Rename**, **Move**, **Copy**, **Trash**, **Delete for good**, **Permissions**, **Properties**, **Open
on PC** (`apps.open`), **Print**. Long press or checkbox: several items; the bar at the bottom copies, moves, trashes, deletes, downloads (zip).
**As root** switch (held, striped): the same through `rfiles.*`, plus owner and group. Search in the folder (names, or content); size by folder
(`du`, live rows). **Edit** opens the editor of ui-code.md (P20), as user and as root; this package shows text files only for reading, in pieces, with a search. Upload: system picker (and drag and drop on computers), progress per file, continues after a lost connection, "name (2)"
instead of overwriting unless he chooses to. Download: Telegram `downloadFile({url, file_name})` (Bot API 8.0), else a link; large files go
straight from the PC. Copy, move, search and sizes are jobs, also as root: the page takes `{job}` from the answer and draws that job's rows from the
topic `jobs`. Empty folder, no permission (with "Open as root"), gone, full disk: each with one sentence. While an upload runs, the tab calls `holdPage()` (contracts 17), so that no new
version is offered and closing asks first.

**For the editor** (P20): **Edit** on a file and "Open as a project" on a folder go to `[pc, 'files', 'code', path]`; while no area `code` is loaded they are absent. The terminal tab gives its view away as `TerminalPane({ pc, id, onPath })` in
`areas/terminal/pane.tsx`, complete with key row, keys, find and reconnecting, for whoever puts it beside something else.

The place **Trash** lists what was thrown away with its old folder; [Restore] per row or selection, [Empty trash] with the held button. girni: "Move to
trash" warns that girni empties the trash every 10 minutes.

### PC side

**Shared code** (`vpc/common/files/`, contracts 18; built with the shared code, used here for `files.*` and by vpc-root for `rfiles.*`), standard
library only: `os.scandir` + `lstat`, sorted and paged on the PC (200 a page); names as bytes (`b` / `path_b` for non-UTF-8); copy and move as jobs of
an own copier (`cp` overwrites a file in place, so a cut would leave half of it) in a process group (cancel ends it); search with `fd` and `rg -n`,
and where the PATH lacks them (girni; `fd` also for root on mercy) with `find` and `grep -rIn -m 3`, with the same prunes `.git node_modules .cache
.venv __pycache__`; sizes `du -x -B1 --max-depth=1` read line by line; text edit: compare sha256, write a temp file beside, restore mode and owner,
`fsync`, `os.replace`, resolve symlinks first; upload target and zip per contracts 15; recursive delete, chmod and chown never follow links.

**Only in this package**: trash with `gio trash -- path`, `gio trash --list`, `--restore` (session bus; mounts that cannot trash, as mercy's
`/tmp`, offer delete for good); thumbnails from GNOME's cache `~/.cache/thumbnails/*/md5(uri).png`
(`uri = 'file://' + quote(path, safe="/!$&'()*+,=:@")`), else `ffmpeg`/`pdftoppm` with time and memory limits (files are untrusted).

## 3. Tests

Terminal: folder named `a b ;#(touch PWNED)` starts there and runs nothing; a flood with a stalled viewer keeps the program running and the
last screen right; queries are answered once and never reach the shell; idle close only when idle; rediscovery after killing the viewer. Real
tmux on private sockets, never `claude-rc`. Files, in the shared code (`test_common_files.py`): `../x`, `/etc/x`, NUL, a link as target refused;
non-UTF-8 name round trip; a changed file refuses the save; resumed upload gives the same sha256, and another file of the same name over a leftover
part starts at 0 and is saved whole; paging of 5000 entries; search and sizes give rows with both sets of tools. In this package: every `files.*` and
`term.*` action answers in the shape of contracts 10.3; trash and restore; a download token works once. Web: line mode sends text and Enter, keys mode
diffs autocorrect ("teh"→"the"), history opens on swipe only when the program has no mouse; the page is held from the start to the end of an upload, also of
one that fails; tabs, split and their return, the key row moved and kept, a saved command per folder and a refused one, the prompts of bash, of a zsh with an arrow and of one with two lines, a find in 10,000 lines; the recorded screen of Claude Code
  without a gap in its boxes, a paste of three lines as one; "As root" draws the same pages from `rfiles.*`, and a
search there shows the rows of the job that the answer named.
