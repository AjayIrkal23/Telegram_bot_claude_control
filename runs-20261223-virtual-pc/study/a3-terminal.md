# A3: a real terminal in the app (study of 23 December 2026, 01:42 to 02:10)

Tested on mercy, with tmux 3.6 and with girni's own tmux package (3.2a-4ubuntu0.4, signature and hash checked, unpacked in scratch).
On girni only plain reads ran (see Open points). Trial sockets, processes and units on mercy are gone; root's shell history was not written.
Code and trial scripts: `study/a3-trials/`.

## Recommendation

- One tmux server per PC on its own socket (`-L claude-term`), started once in its own systemd user scope with `exit-empty off`.
  One session per terminal, every terminal in a scope of its own. Claude's sessions stay on `claude-rc`.
- One viewer = one `tmux attach` in a private pty; the bytes go to xterm.js. tmux does the redraw on reconnect, the resize, and drops
  output that a slow phone cannot take. Flow control: the app acknowledges what it has drawn.
- Scrollback is a separate history view filled by `capture-pane`, not the live stream.
- Root: if the root daemon of `a10` is built, a second tmux server owned by root (tried: it also shows the live folder and program).
  Without it, `sudo -A` inside a pane (tried, works).
- Start from `a3-trials/terminals.py` (106 lines: server, create, list, history, paste, close) and `bridge.py` (88 lines: one viewer).
- Rejected: own pty with own buffer (the replay loses the screen state and the shell dies with the bot, both measured). tmux control
  mode (not tried): the app would have to rebuild screen, cursor and modes itself after each reconnect.

## Exact calls

`term.tmux.conf` (the only config the server reads; never the user's):

```
set -g status off
set -g prefix None            # else Ctrl-B is eaten (new window, detach)
set -g prefix2 None
unbind -a -T prefix ; unbind -a -T root ; unbind -a -T copy-mode ; unbind -a -T copy-mode-vi   (four lines in the file)
set -g mouse off              # programs that ask for the mouse still get it
set -g history-limit 10000
set -sg escape-time 10
set -g window-size latest
set -g default-terminal tmux-256color
set -as terminal-features ",xterm-256color:RGB"     # without it true colour becomes 256 colours
set -g focus-events on
set -g set-clipboard off
set -g detach-on-destroy on
set -s exit-empty off
set -g default-shell /bin/sh  # so that no rc file of zsh runs around the start command
```

Environment of every tmux call: `HOME`, `PATH=/usr/bin:/bin`, `LANG` (fallback `C.UTF-8`), `XDG_RUNTIME_DIR=/run/user/<uid>`,
`DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/<uid>/bus`. The bot's service has no `XDG_RUNTIME_DIR`, and `systemd-run --user` fails without it.

```
T="tmux -u -L claude-term -f term.tmux.conf"
# server, only when `$T display-message -p '#{pid}'` fails
systemd-run --user --scope --collect --quiet --unit=claude-term-server-<hex> [-p OOMPolicy=continue] -- $T start-server
# user terminal; <folder>: '#' doubled and a trailing '/'; check os.access(folder, X_OK) first
$T new-session -d -s <id> -x 100 -y 30 -c <folder> "exec env -i <login env> systemd-run --user --scope --collect --quiet
   --unit=tgterm-<id> [-p OOMPolicy=continue] -- $SHELL -l" ';' set-option -t <id> remain-on-exit on ';' set-option -t <id> @meta <base64 json>
# root terminal without a root daemon (-c /; the folder is an argument, never part of a command string)
"exec env -i HOME=/home/<user> PATH=/usr/bin:/bin LANG=.. TERM=tmux-256color SUDO_ASKPASS=/home/<user>/.claude/scripts/sudo-askpass.sh
 /usr/bin/sudo -A -H -- systemd-run --scope --collect --quiet --unit=tgterm-<id> [-p OOMPolicy=continue] --
 /bin/bash -c 'cd -- \"$1\"; shift; exec /usr/bin/env \"$@\" /bin/bash -l' bash <folder> COLORTERM=truecolor"
```

`OOMPolicy` on a scope only where `systemctl --version` is 253 or higher (not on girni). With a root daemon: the same calls as root on
`-S /run/<daemon>/term.sock`, a root-owned copy of the config, `-c <folder>`, pane `exec systemd-run --scope ... -- env -i HOME=/root ... /bin/bash -l`.

Viewer (`bridge.py`):

```
master, slave = pty.openpty(); ioctl(master, TIOCSWINSZ, rows, cols)
Popen(["setsid", "--ctty", *T, "attach", "-t", "=<id>"], stdin=slave, stdout=slave, stderr=slave, env={HOME, PATH, TERM=xterm-256color, LANG})
```

- Gather output for 10 ms and send it as one binary message. Never decode one read as text: it can end inside a character.
- Stop reading above 64 KB unacknowledged, read again under 16 KB.
- Answer tmux's questions there and then (`ESC[c`, `ESC[>c`, `ESC[>q`, `ESC]10;?`, `ESC]11;?`) and remove them, with `ESC[?996n`,
  `ESC[14t` and `ESC[18t`, from what goes to the app.
- Input is written non-blocking. Resize is the same ioctl, clamped to 10..500 by 5..300. Closing the pty only detaches.

```
$T capture-pane -p -e -J -t =<id>: -S -10000 -E -1          # history; rstrip each line (3.2a pads joined lines)
$T load-buffer -b tg-<id> -   (text on stdin)  ;  $T paste-buffer -d -p -b tg-<id> -t =<id>:      # no -r: newline becomes Enter
$T list-panes -a -F <session_name, @meta, session_created, session_activity, window_activity, session_attached, pane_dead,
                     pane_dead_status, alternate_on, mouse_any_flag, pane_current_command, pane_current_path; tab between>
systemctl [--user] show tgterm-<id>.scope -p TasksCurrent --value      # 1 = only the shell
$T kill-session -t =<id>
sudo -A systemctl stop tgterm-<id>.scope       # root terminal: always
systemctl --user stop tgterm-<id>.scope        # user terminal: only for "close and stop everything"
```

## Environment and secrets

- `<login env>` is the `env -i` part of `sessions.in_login_shell` (split it into `login_env()` and use it for both), then `$SHELL -l`.
  On mercy the real zsh was ready in 0.8 s with `TERM=tmux-256color`, `COLORTERM=truecolor`, `LANG=en_US.UTF-8`, and no variable name
  matching `TELEGRAM|ALLOWED_USER|DENY_TEXT|TOKEN|SECRET|PASS|API_KEY`.
- `SSH_AUTH_SOCK` is not passed; `/run/user/1000/gcr/ssh` exists on mercy. Add it if SSH keys with passphrases should work.
- girni is X11: `in_login_shell` sets `DISPLAY` only for Wayland. Add `DISPLAY=:0`, `XAUTHORITY=/run/user/1000/gdm/Xauthority` (exists).
- No bot secret is in the environment, but the same user can read the bot's `.env` and `/proc/<bot>/environ`. Both users are in the
  `docker` group and have the askpass helper (root without typing: shown on mercy here, on girni by `a10`). A user terminal is therefore
  as powerful as a root terminal.

## Root

- mercy has sudo-rs 0.2.13. `env -i HOME=.. PATH=.. SUDO_ASKPASS=.. setsid -w sudo -A id -u </dev/null` printed `0`: no terminal needed.
  The helper reads `$HOME/.claude/.env`, so `HOME` must be the real home. It is not NOPASSWD (`sudo -n` refuses).
- Holding time: without a terminal the cached credential served only the same parent process. No `timestamp_timeout` is set (sudo's
  documented default is 15 minutes). It hardly matters, because the helper answers every `sudo -A`. A running root shell never expires.
- `sudo -i` jumps to `/root`. `sudo -s` starts `$SHELL` (zsh), and root has no `.zshrc`. `tmux -c /root` as the user gives no error and
  starts in the home folder. Hence `cd` inside the root process and an explicit `/bin/bash`.
- `use_pty` is on: sudo runs the shell on a second pty; resizing still arrived (100x33). tmux reports `sudo` and no folder.
- Ending: `kill-session` ended the shell and its jobs, but `nohup` and `setsid` children kept running as root. With the scope,
  `systemctl stop` left nothing.

## Limits, idle time-out, restarts

- 8 terminals per PC. Trial with 8 viewers, each printing 200000 lines: server 20 MB, 8 attach clients 59 MB together. A full history of
  200 columns in true colour took 52 MB (3.2a) to 70 MB (3.6) per terminal.
- History 10000 lines; window 64/16 KB; input message at most 64 KB; paste at most 1 MB (1 MB arrived complete in 0.5 s).
- Idle: close only when there is no viewer, `TasksCurrent` is 1, and neither `session_activity` (keys, attach) nor `window_activity`
  (output) moved: root after 30 minutes, user after 24 hours. Never close a busy one; show what runs. The lock time of the PIN is `a10`'s.
- `remain-on-exit on`: a shell that failed stays readable with `pane_dead_status`; the app closes those that ended with 0.
- Restart or crash of the bot or agent: terminals and history stay; the attach clients die with it (SIGKILL tried) and the app attaches
  again. Rediscovery is `list-panes` with `@meta`. Reboot or power off: everything is gone; the app can remember folders and offer them.
- Both PCs run `systemd-oomd` with `kill` on `user@1000`. It kills whole cgroups, which is why each terminal has its own.

## What works where

| What | mercy (tmux 3.6, systemd 259) | girni (tmux 3.2a, systemd 249) |
|---|---|---|
| attach, repaint, 256 and true colour, UTF-8 with `-u` | tried | tried with girni's tmux on mercy, also with `LANG=en_IN` |
| mouse, bracketed paste, keys, resize, two viewers | tried | tried with girni's tmux on mercy |
| flood, Ctrl-C, reconnect, history | tried | tried with girni's tmux on mercy |
| vim, nano, htop | tried | tmux tried; girni has `vim.tiny`, nano 6.2, htop 3.0.5 (not run there) |
| login shell | zsh, tried | bash, not tried |
| scope per terminal, idle count | tried | not tried on systemd 249; no `OOMPolicy` for scopes there |
| root via `sudo -A` | tried (sudo-rs) | not tried (sudo 1.9.9) |
| root-owned tmux server | tried | not tried |

## Trials (scripts `a3-trials/tN.py`, run as `TMUX_BIN=<tmux> python3 tN.py`)

```
t1  RGB feature: 38;2;255;100;7 and 38;5;208 reach the viewer; without it 38;5;202. Client without -u and locale: box, CJK, emoji lost.
t2  app asks ?1000h ?1006h: SGR click and wheel arrive; asks nothing: nothing. ?2004h: paste arrives bracketed. Up, ^C, ^D, Tab, Alt, é unchanged.
t3  3.6 asks ?996n c >c >q OSC10 OSC11 18t 14t. Lone Esc just after attach: 501 ms unless c, >c, >q and colours were answered (15 ms);
    8 s later 15 ms even unanswered. 3.2a: always 15 ms.
t4  A reply 10 s late, or sent a second time, reaches the pane as typed text (both versions).
t5/t6  yes | head -c 50M: program ended after 5.7-6.1 s for every reader; viewer got 1.3-2.0 MB (fast), 0.5 MB (100 KB/s), 31 KB
       (stalled 8 s); last screen right. Endless yes with a stalled viewer: Ctrl-C ends it in 2-27 ms. Server peak 41 MB.
t17 bridge.py, viewer at 50 KB/s: last screen after 7.1-7.4 s, at most 64 KB unacknowledged, about 150 messages of 1 KB.
    Without the 10 ms gathering the messages were a few bytes each, and a viewer spending at least 1 ms on each was not done after 40 s.
t7  window follows whoever typed last (44x20 <-> 150x40); reattach repaints the screen only; capture-pane gives the older lines.
    Without the alternate screen a 30 KB/s client saw 1814 of 20000 lines: the live stream is no scrollback.
t8  default keys: Ctrl-B c and Ctrl-B d never reach the program. With prefix None and unbind -a all keys arrive.
t9  vim, nano, htop drawn, resized to 60x20 and left again; vim and htop ask for the mouse.
t10 own 64 KB buffer: after 80 page-downs in vi the alternate-screen switch is gone and the replay starts inside a sequence.
t12/t14  3.6 puts each pane in tmux-spawn-*.scope, 3.2a leaves it with the server. Own scopes and the server start work with both.
t22  terminals.py + bridge.py, both tmux: user terminal in folder "a b ;#(touch PWNED)", root terminal in /root; list, paste, close.
    Nothing injected; the closed root terminal left nothing; a user's setsid child survived a plain close and not "everything".
t23  root-owned server with bridge.py (3.6): viewer shows root, tmux reports path=/var/lib cmd=bash, nothing left after close.
```

## Traps

1. Every tmux call needs `-u`: girni's `LANG=en_IN` has no "UTF-8" in its name and box characters were lost without it.
2. Terminal questions answered late or twice are typed into the shell; xterm.js 6.0.0 does not answer `ESC[>q`. The bridge answers alone.
3. xterm.js turns the mouse wheel into arrow keys in the alternate screen, which tmux always uses: a wheel at the prompt walks history.
4. Without gathering, output leaves in pieces of a few bytes. Without the acknowledgement window a relay buffers many seconds.
5. Without `exec` in front of the pane command tmux reports `sh` as the running program.
6. `kill-session` is not the end of a root terminal; stop the scope.
7. A paste into bash or zsh waits for Enter (bracketed paste), as on the desktop. The paste button must not look broken.
8. Right after `kill-server`, `new-session` can fail with "server exited unexpectedly" (seen with 3.2a). Keep the server, never kill it.
9. A second viewer of another size sees the terminal cropped or padded until it types; the phone's keyboard changes the rows. Debounce.
10. The socket is in `/tmp/tmux-<uid>`: a unit with `PrivateTmp` would lose it at each restart (not tried).

## Cannot be done

- A terminal surviving a reboot. Scrolling back further than the history limit.
- Quick typing through this relay: a TCP connect from mercy to 51.21.151.81 took 176-182 ms; `a9` measured 0.36 s per key echo.
- The current folder of a root terminal when it runs through `sudo` in a pane (the root-owned server can).
- Two viewers of different size, each with its own layout.
- A user terminal that cannot become root, as long as the askpass helper and the `docker` group stay.

## To install

Nothing on mercy or girni: tmux, setsid, systemd-run and the Python standard library are enough. The app (built on mercy) needs the npm
packages `@xterm/xterm` 6, `@xterm/addon-fit` and `@xterm/addon-unicode11`.

## What the other parts must know

- **Relay:** one channel per terminal, binary frames, no buffering of its own; the app's acknowledgement must reach the PC.
- **Protocol:** `list`, `new {folder, root, title, cols, rows}`, `attach {id, cols, rows}`, input and output (binary), `resize`,
  `ack {bytes}`, `history`, `paste`, `close {id, everything}`, and per second `{alternate_on, mouse_any_flag, command, folder, dead, status}`.
- **App:** `term.write(bytes, done)` then `ack`; send `onData` and `onBinary`; debounce resize (150 ms); load unicode11. Wheel and swipe:
  when `term.modes.mouseTrackingMode` is `none` and `alternate_on` is 0, open the history view (`attachCustomWheelEventHandler`); else
  let xterm.js handle it. History view: scrollable text with selection and copy. Phone: key bar (Esc, Tab, Ctrl, Alt, arrows, `| / - ~`,
  Home, End, PgUp, PgDn) and an own input line as fallback: xterm.js has open Android input bugs (issues 3600, 6250, 6259, 6289) and
  little touch support (5377). Call `Telegram.WebApp.disableVerticalSwipes()`.
- **Security:** every terminal needs the PIN, not only root ones. On girni anybody with the `docketrun` login can attach to the user's tmux,
  and so to a root pane in it; the root-owned server closes that for root panes. What root runs or reads (code, config) must be root-owned.
- **Agent:** asyncio; no `pty.fork` in a process with threads (`setsid --ctty` instead); sort the list by `session_created`.
- **Chat side:** can use the same terminals with `send-keys` and `capture-pane`.

## Open points

- **girni, not run.** A permission check refused `tmux -L claude-rc list-panes` there (a read of the running Claude sessions), because
  the owner has not asked for it. No tmux server there was touched and no sudo ran. Left to do, after his word ("run the terminal
  trials on girni"):
  `t1`, `t2`, `t17`, `t14` with its own tmux, one `sudo -A` root pane, `sudo -A sudo -V`, and a bash login pane. The scripts name
  mercy's repository and askpass paths; change them first.
- Nothing was looked at on a phone or in Telegram's web view; the keyboard behaviour there is the main risk left.
- Desktop logout and suspend were not tried (both users linger; `logind.conf` on girni has no change).
