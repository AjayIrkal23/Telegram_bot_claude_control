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
can be seen from phone and computer together. On computers from 960 px: list left, terminal right, optional split mercy │ girni.

Terminal view:

```
[‹] build · mercy        [history][⋯]     ⋯: rename, paste, copy screen, font size, close
│ xterm.js                                         │
[ type a command here…                      ] [Send]     line mode (default on phones)
[Esc][Tab][Ctrl][Alt][←↓↑→][|][/][-][~][PgUp][PgDn][Home][End][Paste][Select][Hide]
```

- **Line mode** (phone default): a textarea with autocorrect off; Send does `term.paste(text)` then Enter. iOS smart punctuation is turned back
  into ASCII and shown before sending.
- **Keys mode** (vim, htop, passwords, Tab): an own hidden textarea compared after each input (as noVNC does): send DEL for removed
  characters, then the added ones. Latched Ctrl sends `code & 31`, Alt sends `ESC + key`.
- **Select** or a long press: a sheet with the history as selectable text ("Copy all", search). **Paste**: a field; more than one line asks.
- Pinch sets the font size 8-24. `disableVerticalSwipes()`. Computers: Ctrl+Shift+C copies, Ctrl+Shift+V / Shift+Insert paste, `mouseEventsRequireAlt`.
- **History** view: `term.history` (colour codes off), search, copy; a wheel or swipe opens it when the program has not asked for the mouse
  and is not on the alternate screen.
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
Places: Home · CODE_FILES · Downloads · Trash · Drives · / (as root)
~/Downloads ›                               sort: name ▾  hidden ○
📄 report.pdf            2.1 MB   today 10:12
📁 photos                —        yesterday
[ + New folder ]  [ Upload ]
```
(Icons are Tabler icons, not emoji.) Row tap: folder opens; file → preview sheet (image, PDF pages, video still, text first or last 256 KB) with
actions **Download**, **Edit** (text), **Rename**, **Move**, **Copy**, **Trash**, **Delete for good**, **Permissions**, **Properties**, **Open
on PC** (`apps.open`), **Print**. Long press or checkbox: several items; the bar at the bottom copies, moves, trashes, deletes, downloads (zip).
**As root** switch (held, striped): the same through `rfiles.*`, plus owner and group. Search in the folder (names, or content); size by folder
(`du`, live rows). Editor: textarea with line numbers, keeps CRLF, only text files up to 256 KiB, "Changed on the PC since you opened it"
with [Load again]. Upload: system picker (and drag and drop on computers), progress per file, continues after a lost connection, "name (2)"
instead of overwriting unless he chooses to. Download: Telegram `downloadFile({url, file_name})` (Bot API 8.0), else a link; large files go
straight from the PC. Copy, move, search and sizes are jobs, also as root: the page takes `{job}` from the answer and draws that job's rows from the
topic `jobs`. Empty folder, no permission (with "Open as root"), gone, full disk: each with one sentence.

The place **Trash** lists what was thrown away with its old folder; [Restore] per row or selection, [Empty trash] with the held button. girni: "Move to
trash" warns that girni empties the trash every 10 minutes.

### PC side

**Shared code** (`vpc/common/files/`, contracts 18; built with the shared code, used here for `files.*` and by vpc-root for `rfiles.*`), standard
library only: `os.scandir` + `lstat`, sorted and paged on the PC (200 a page); names as bytes (`b` / `path_b` for non-UTF-8); copy and move as
jobs with `cp -a` / `mv` in a process group (cancel kills it); search with `fd` and `rg -n`, and where the PATH lacks them (girni; `fd` also for
root on mercy) with `find` and `grep -rIn -m 3`, with the same prunes `.git node_modules .cache .venv __pycache__`; sizes
`du -x -B1 --max-depth=1` read line by line; text edit: compare sha256, write a temp file beside, restore mode and owner, `fsync`,
`os.replace`, resolve symlinks first; upload target and zip per contracts 15; recursive delete, chmod and chown never follow links.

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
diffs autocorrect ("teh"→"the"), history opens on swipe only when the program has no mouse; "As root" draws the same pages from `rfiles.*`, and a
search there shows the rows of the job that the answer named.
