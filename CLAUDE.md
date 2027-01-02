<!-- dox:child v1 -->
# `Telegram_bot_claude_control/` — Telegram → Claude Code Remote Control launcher

## What lives here

One Telegram bot for his PCs, one or many. The chat is **one panel**: a single message that changes in place (`panel.py`).
`/start` shows it fresh at the bottom; with several PCs the first page is "Your PCs" with a line and a button for each. Every page
starts with the PC it is about and has a way back. No reply keyboard; the "/" menu has `/start /projects /sessions /status`,
`/guard` while some PC has Face Guard and `/lock` while some PC has Docketrun Assist.

It is written with python-telegram-bot 21 (venv `.venv`), lists the project folders of a PC and, on tap, offers New
session / Resume a chat. New starts `claude remote-control --spawn same-dir --name <folder>` in that folder inside a
detached tmux session; Resume lists the folder's past chats by title and runs `claude --resume <id>
--remote-control=<folder>` (the interactive TUI with Remote Control on). Either way the panel shows the claude.ai/code
link. Runs as an always-on **systemd system service** `claude-rc-bot` on each PC, as the user of the PC: starts at boot
without a login, restarts on crash.

**One listener at a time, no PC orders another.** Telegram gives a bot's messages to one listener only, so the PCs take turns
(`listener.py`, contracts 26 in the notes of Docketrun Assist). A request that names a PC is carried out by the bot of that PC;
for one that does not listen, another draws "does not answer" (`pcs_ui.py`) and does nothing else. Which PCs there are stands on
the bot itself (`board.py`); a peer link of the app (`peerway.py`) only makes it faster. No PC needs access to another. The bot
works without the app and the app without the bot. A code that asks for a PC by its name is a bug.

**Files.** What he sends to the bot goes into a folder of the PC he taps ("From Telegram" until he allows another in the app); files of a
PC come into the chat only while he allows that in the app Docketrun Assist (`vpc/`), for an hour at most.

**Docketrun Assist in the chat.** Only a PC whose `info` has a `vpc` (`~/.config/vpc/agent.json` exists there) has the app: rows with
`web_app` buttons on its page (Open, Screen, Terminal) that lead to the page that lists all PCs, else to its own; `[Status]` (every PC
has it, without the app it says what the app would add); `/status`, `/lock`; the menu button "Assist"; the buttons
`vpc:lock|deny|remove|notme|loginoff|closedoor` under the messages of `vpc-root`. The chat only looks and takes access away:
whatever changes a PC asks first, and its button works once, for 60 s (`marks.py`).

How the chat looks and words things, and what the owner sent back: [`DESIGN.md`](DESIGN.md).

## Key files

| File | Role |
|------|------|
| `agent.py`, `project_folders.py` | every action of one PC as plain JSON in and out. The bot calls `OPS` directly (`pcs.call`); the app starts `python agent.py` (its `main()`) for the bot's functions. A new action goes here and into `OPS`. `mark(name)` is the short hash a button carries; `find` / `session` look it up again, `stop_older(before)` stops what ran before an account switch. `vpc` / `app_page` ask the agent of Docketrun Assist on its socket. Two folders of projects with the same last name get the shortest end of the path that tells them apart |
| `listener.py`, `listen_take.py`, `listen_stand.py`, `listen_faults.py`, `listen_tell.py` | the one listener: it calls `getUpdates` itself (the application has `.updater(None)`), looks without taking while it stands by, hands over, refuses for a PC that is off, and writes `~/.local/state/claude-rc-bot/alive.json` (only after Telegram answered or the state changed; the setup reads it). A stop cancels its loop again until it ends: under Python 3.10 a library can swallow a cancel |
| `whose.py`, `book.py`, `marks.py` | who a request belongs to and whether it changes something (a new kind of button needs a row, `test_whose.py`); each update written down before it is done, so once (`book.sqlite` beside `alive.json`); the second tap |
| `board.py`, `pcs_list.py`, `pcs.py`, `pccall.py`, `peerway.py` | the list of the PCs on the bot (`PC_NAME`, `PCS` only while Telegram refuses the list), `call` for this PC, and the faster way over the app's peer link |
| `serving.py` | how it runs: settings read anew at SIGHUP, the certificates of the system, the listener with `peerway.watch`, `bye` at the end, the menu button when the PC that had it is gone for 60 s |
| `bot.py` | the router: `ROUTES` maps the kind of a button to a page; commands, typed words (login step, else search on the PC he is on; his message is removed), `guarded()` turns errors and a page that Telegram refuses into pages and sends what is still owed. A tap on a button of a note beside the panel draws a new panel and removes the note; a tap on an older panel makes that one the panel. `allowed()` is the first line of every handler |
| `pcs_ui.py`, `lockall.py`, `vpc_tap.py`, `vpc_plain.py` | a PC that does not answer and taking it off the list; lock everything; the buttons under the messages of `vpc-root`; the status page of a PC without the app |
| `ui.py` | who may use the bot (`allowed`, `ALLOWED_USER_IDS`), the owner (the lowest id) and the PC that a button or a remembered name means |
| `panel.py`, `sweep.py`, `tasks.py` | the one message: `Screen` (only the newest request may draw), one popup per tap, flood waits, "not modified", an edit tried again after an error of the network (a new message only when it surely never left: it could come twice), a new panel when the old one cannot be edited, notes beside the panel, the saved state `~/.cache/claude-rc-bot.panel.json` (panel id, PC, half-done login, ends still owed). `finish` tells the end of a work that ran by itself (a tap with `wait=False`, else it could hold a stop of the bot for minutes), keeps it in `owed` while Telegram does not take it, and `tell_owed` sends it at the next tap or command. `sweep.py` takes messages away; what Telegram does not take away stays in `doomed` and goes with the next panel. `tasks.py`: jobs nothing waits for, and `once` |
| `views.py`, `project_views.py`, `session_views.py`, `login_views.py`, `vpc_views.py` | every page as `(HTML, button rows)`, pure functions, no I/O. Symbols ● ○ ◐ ✓ ✕ ‹ ↻; blue = the next step, green = ready to open, red = ends something. Text from a PC goes through `views.esc` / `views.cut`, which also drop half characters that Telegram refuses |
| `home_ui.py`, `project_ui.py`, `session_ui.py`, `account_ui.py`, `github_ui.py`, `guard_ui.py`, `vpc_ui.py` | the flows: fetch from the PC, draw. `session_ui` joins a second tap onto the start / stop already running; `vpc_ui` does the same for a speed test. `vpc_calls.py` is what `vpc_ui` asks of a PC: a change is one however often it is tapped, its failure is told also when he has gone elsewhere, and a lock starts before anything is drawn |
| `menu.py`, `vpc_menu.py`, `assist.py` | the "/" menu, sent until Telegram has it and again when what it lists changes. `vpc_menu.py`: `/status` and `/lock`, and the menu button of the chat, set at every start of listening (a button that no PC of his set is replaced and told once). `assist.py`: which page the chat's buttons open |
| `guard_ui.py` | A PC has Face Guard unless its `FACE_GUARD_URL` is empty; it says so in the list (`guard`), and only its pages and `/guard` show it. The panel page and the daemon's alerts share `fg:lock` / `fg:unlock` / `fg:status`; only the panel keyboard has a way back (`m:<PC>`), which is how the two are told apart. `on_guard_button` is registered BEFORE `on_button` (first match wins): an alert is edited (a photo alert gets a new status message; daemon down → one line), the learning photo's `fg:ok:<12 hex>` / `fg:no:<id>` approve or forget and drop the buttons; anything not matching the full regex is ignored, so no path is built from junk. A button of the panel acts only on its own PC (the other one's is answered by a refusal); an alert that cannot be edited any more (older than 48 hours) is answered by a new message |
| `files_ui.py`, `files_kept.py`, `files_work.py` | files he sends: `take` gathers what comes within 2 s into one question, `ask` draws it, `put` brings them in the background, `wake` goes on after a start. `files_work.py` is what runs after a tap: bringing files, telling the end. The questions lie in `~/.cache/claude-rc-bot.files.json`; a PC that a peer link reaches gets a copy |
| `files_out_ui.py`, `files_views.py` | files of a PC for the chat (the agent of the app decides at each request); the pages |
| `chatfiles.py` | what a PC does with files: `targets`, `receive` (limits, never over a file, the same file of the same message only once), `send_files`; the book of what went through, `~/.cache/claude-rc-bot.went.json`. Uses `vpc/common/files` (names, saving, the Bot API over urllib) |
| `github.py`, `github_ui.py` | `gh auth login` in tmux session `auth-github`; the page has the one-time code with a copy button and changes when he has entered it. A login that nobody finishes ends by itself after `WAITS` (16 min; that of claude after an hour). A code that is waited for lies in `~/.cache/claude-rc-bot.github.json` (0600, beside the panel's state), and `github_ui.wake`, called at the start of the bot, waits for it again |
| `deploy.sh`, `requirements.txt` | `deploy.sh` no longer copies anything: it says what to do instead and ends with 1. The bot of a set-up PC runs from `/opt/vpc` |
| `account.py` | `claude auth login` in tmux session `auth-login` (bot socket; not `rc-*`, so `list_sessions`/`stop_all` never see it): `start(email)` ends an unfinished one (`login_pane.begin`), runs `sh -c 'BROWSER=true timeout … claude auth login --email <q> && claude auth status --text'` in `in_login_shell` with `remain-on-exit`, returns the `LINK_RE` link via `wait_for_url`; `submit(code, seen)` = `gone` without typing only when both are so (`outdated`): a newer login than the one the sender had `seen` waits (begun in the chat or in the app), and the code's `#<state>` is not that of its link. Today's link has no `state`, so the beginning of its `z-…` word tells logins apart (`state_of`). A state that merely differs is typed: nobody has seen yet that claude's page gives it back, and a wrong guess would lock him out of every login. Else `send-keys -l -- <code>` + Enter, waits ≤30 s (`login_pane.outcome`) → `ok`/`failed`/`pending`/`gone`; `screen()` = pane tail minus the link; `current()` = `~/.claude.json` `oauthAccount` email (+ `planDisplayName`) |
| `login_pane.py`, `processes.py` | the pane of a login (`claude`, `gh`): `begin`, `end` (at once and with all it started), `outcome`, `alone` (one at a time over chat and app). `processes.py`: a tree of programs read from `/proc` and how it is ended |
| `claude_code.py`, `terminal_env.py` | what claude shows and asks: `wait_for_url` (the link, the trust prompt, `PICKERS`), `trust`, `refuse_unreadable` (a folder name that is not UTF-8). `terminal_env.py`: the environment of a terminal at this PC (`login_env`, `in_login_shell`), also for the terminals of the app |
| `face_guard.py` | client for the face-guard daemon (`FACE_GUARD_URL`, default `http://127.0.0.1:8765`, spec `~/CODE_FILES/face_detect/plan-2026-10-08-face-guard.md`): `call(method, path)` = `httpx.AsyncClient`, 5 s timeout, header `X-Face-Guard: 1`; connect/timeout/HTTP-error/non-JSON → `Unreachable(reason)`; `status_text` renders state, reason, since (local time), paused-until, camera, seen faces |
| `history.py` | `list_chats(folder)`: `~/.claude/projects/<path, non-alnum→'-'>/*.jsonl`, newest first, max 50; skips files with no prompt and other folders whose path encodes the same (`cwd` check); title = customTitle > agentName > aiTitle > summary > first prompt. The path counts as claude's JavaScript counts it: a character above U+FFFF is two dashes, and a name over 200 characters is cut and has a hash behind it |
| `projects.py` | the project folders (`roots`, `list_projects`: visible dirs only, none for a root that is not there; `resolve_project`: direct child of root only — no `..`/slash/symlink escape) and the commands that start claude (`claude_cmd`, `resume_cmd`). The app's file and code areas use `list_projects` too |
| `sessions.py` | tmux on its own socket `-L claude-rc`: `start` (reuses a live session per folder, replaces a dead one, `remain-on-exit on`, duplicate/name-clash safe; claude gets into the folder through `env -C`), `new_session` (asks again when the tmux server is just going), `list_sessions`, `running` (how many run; None when tmux refuses, and the card and page of a PC stay), `links` (of all sessions with one look: the app asks every 5 s), `find`, `wait_for_url` (`claude_code.py`), `output`/`tail`, `stop` (Ctrl-C → wait ≤`GRACE` 60 s for the pane process + descendants → SIGTERM survivors → wait ≤15 s → kill-session; chat and app are two processes, so a lock file beside the tmux socket makes the second one wait, and the tmux option `@stopping` keeps the moment of the Ctrl-C: the list shows it, and whoever goes on after a stop that died sends no second one), `clear` (only sessions that have ended; a button "Clear" never goes through `stop`, which would end one that runs again), `stop_all`; `python sessions.py shutdown` = the unit's ExecStop. `in_login_shell`, `login_env`, `trust` and `PICKERS` are also found here |
| `test_stopping.py`, `test_left.py`, `leftovers.py` | one session stopped from two processes; what a login and a test run leave behind, counted in `/proc`; `leftovers.guard` ends the tmux server of a test run that was killed |
| `test_core.py`, `test_trouble.py`, `test_pcs.py`, `test_agent.py` | pytest: real tmux with fake commands on a per-run socket (never `claude-rc`), nasty folder names, a tmux or a disk that is stuck, stop semantics, env/secrets, trust races, Claude and GitHub login against fake `claude` / `gh`, the bot on its own PC and how it starts |
| `test_listener*.py`, `test_listen_sim.py`, `test_two_pcs.py`, `test_listen_files.py`, `test_listen_refusal.py`, `test_book.py`, `test_marks.py`, `test_board.py`, `test_whose.py` | one bot on several PCs against `faketelegram.py`: `listenrig.py` (a real listener, numbers made small), `listensim.py` + `listensim_line.py` (many PCs in simulated time), `pcproc.py` (PCs as processes), `fakepcs.py`. A refusal still owed after a crash has the page that the request would have got |
| `test_listen_off.py`, `test_pcs_list.py` | a PC that was taken off the list takes no turn at the bot until a setup joins it again, whatever the list says meanwhile |
| `fakehttp.py` | the plain HTTP under `faketelegram.py`: the requests of the library and of urllib come in, JSON with a `Date` goes out |
| `test_home.py`, `test_pcs_ui.py`, `test_pcs_off.py`, `test_peerway.py`, `test_wire.py` | the first page with one, two and twenty PCs; a PC that does not answer; taking one off while he taps on; the agent's peer requests; what really goes to Telegram |
| `test_peer_question.py`, `test_peer_kept.py`, `test_peer_day.py`, `test_peer_forget.py`, `test_board_same_name.py` | two PCs and more: a question about files from another PC (what is refused, what is kept), the normal ways through the real mailbox of the agent, a PC set up again under the name of a removed one |
| `test_panel.py`, `test_flows.py`, `test_sessions_ui.py`, `test_logins.py`, `test_github_ui.py`, `test_github_restart.py`, `test_panel_seams.py`, `test_guard.py` | the chat, driven by button labels against `fakechat.py` (a chat that refuses what Telegram refuses: `chatrules.py`; the PCs behind it: `fakeside.py`). `conftest.py` gives every test its own tmux socket and panel state file |
| `test_standby_ui.py` | this PC stands by, or he leaves a page just before a start of the bot: what runs never ends on a page that is not its own |
| `test_taps_ui.py` | a tap counts once: the second one on a button that does something does nothing more, also after a start of the bot |
| `test_accounts.py`, `test_claude_code.py`, `test_history.py`, `test_terminal.py` | the two logins with a real tmux and fake `claude` / `gh`; what claude shows and asks in its pane; the past chats of a folder; the display of the desktop |
| `test_login_faults.py`, `test_login_ends.py`, `test_guard_faults.py` | the Claude login and Face Guard when something comes in between |
| `test_send_ui.py`, `test_send_again_ui.py`, `test_send_faults_ui.py`, `test_send_out_ui.py`, `test_send_out_faults_ui.py`, `test_send_wire_ui.py`, `test_send_end_ui.py`, `test_send_left_ui.py`, `test_chatfiles.py`, `test_chatfiles_out.py` | files: into a PC, when something breaks, out of a PC (with the PCs of `fakefiles.py`), over the real library, how the end is told, what he has left open, the disk and a Bot API of the test's own |
| `test_send_away_ui.py` | files for a PC that the bot is not on, work that counts for the tap that asked, and a stranger gets nothing |
| `test_vpc_*.py`, `fakeassist.py` | Docketrun Assist in the chat: pages, devices, speed test, commands, message buttons, menu button, what goes wrong; `fakeassist.py` gives a fake PC the answers of its app |
| `test_bot_faults.py`, `test_chat_breaks.py`, `test_pages.py`, `test_deploy.py` | a silent Telegram, a wrong clock, junk answers; each call to Telegram of eleven flows failing in turn, many taps at once; every button of every page with bad names; `deploy.sh` touches nothing |
| `test_views.py`, `vpc/tests/chatlook/` | how rows of buttons stand (`views.paired`: two in a row only when both labels are short, a phone cuts a long one); every page drawn as a picture and every button pressed, also the messages of `vpc-root`: a button that nobody reaches or that is cut off fails it |
| `vpc/systemd/claude-rc-bot.service` | the system unit that the setup installs: `Restart=always`, `KillMode=process`, `ExecReload` = SIGHUP (settings without the token), `ExecStop` (stops sessions cleanly only when the system is shutting down), `OOMPolicy=continue` |
| settings (0600) | the file of `BOT_ENV`, else `~/.config/claude-rc-bot/bot.env`, else `.env` — template `.env.example` |

## Ops

- Status / logs: `systemctl status claude-rc-bot` · `journalctl -u claude-rc-bot -f`
- A set-up PC runs the bot from `/opt/vpc`: a change reaches it with the package of Docketrun Assist (`vpc/release.sh`, then install it on each PC;
  back with `sudo vpc setup --back`). Open Claude sessions survive. After editing the settings: `sudo systemctl reload claude-rc-bot`; a new token
  needs a restart. A new module must be listed by git: what `.gitignore` leaves out does not get into the package.
- First setup of a PC: the package of Docketrun Assist (`install.sh` beside it). It writes the settings and installs the unit.
- See the sessions yourself: `tmux -L claude-rc ls` · attach `tmux -L claude-rc attach -t rc-<name>`.
- Tests: `.venv/bin/python -m pytest -q` (`pytest.ini` keeps it to the root; those below `vpc/` have a venv of their own); run them on girni too, its tmux (3.2a), Python (3.10) and shell (bash) differ.
  `conftest.py` sets `CLAUDE_RC_SOCKET` before anything imports `sessions`, and has to stay the first to do so: it ends that server after every test, and on `claude-rc` that would end every real session.

## Gotchas

- girni's tmux 3.2a: `pane_start_path` does not exist (`@folder` is ours), without `-u` it prints `_` for tabs and special characters when the
  caller has no UTF-8 locale, and it leaves ended processes uncollected, which `_started` counts as gone.
- GitHub: never copy a token to the other PC and never call `gh auth logout`; since gh 2.107 it revokes the token on GitHub for everybody who has it
  (2026-12-23). The token lies in gh's file, not in the keyring, which is locked after a restart until somebody logs in at the screen.
- A button's data says all it needs: `<kind>:<PC name>:<mark>` (≤ 64 bytes; `mark` = the short hash of a folder or
  session), so it works after a restart and on the other listener, and never acts on another PC or folder than it says.
  Never put a list position or a PC index into it. Only the button after a question carries more, a one-time mark held
  in memory (below).
- python-telegram-bot 21.11.1 knows no button `style`; it goes through `api_kwargs`. Button icons need a Premium owner.
  `<tg-time>` (date and time written by his app) is plain HTML.
- A tap may be answered once: `Screen.toast` holds that rule. Bots delete messages only within 48 hours, so an older
  panel loses its buttons instead. A reply keyboard can only be removed by sending a message.
- Each PC keeps its own panel id. A tap on a panel that another PC drew makes it this PC's panel; the one it had goes with the next `/start`.
- `agent.py` imports `chatfiles.py`, and that `vpc.common`: without `vpc/__init__.py` and `vpc/common/` in this folder the bot does not start, on any PC.
- `agent.py` and `chatfiles.py` also run without python-telegram-bot (as the program that the app starts from `/opt/vpc`): nothing of the chat is imported there.
- The bot token stands in the address of every request to Telegram, and urllib keeps that address in its errors. `vpc/common/files/telegram.py` says each error
  in its own words, outside the `except`; inside, the new one would carry the old one along.
- Telegram gives a bot files of at most 20 MB and takes 50 MB in one message. What is larger is named, with a button into the app.
- claude is launched via `sessions.in_login_shell` (`env -i … zsh -lic '<claude cmd>'`), so it gets
  exactly the terminal's env: base PATH from `/etc/environment` (like PAM: `/snap/bin` …) + the rc files
  (nvm `npx` — without it every npx MCP server fails to start), the `claude` alias (`LEAN_CTX_AGENT=1
  BASH_ENV=~/.bashenv`), keyring/dbus via `/run/user/<uid>` (lingering is on: `gh auth` works), the
  desktop display (`WAYLAND_DISPLAY`/`DISPLAY`/`XAUTHORITY`) only while logged in to the desktop, and
  NONE of the bot's `.env` secrets. `_tmux` also runs tmux with a minimal env (`TMUX_ENV`), because the
  tmux server keeps its starter's env forever (`show-environment -g`). Keep both that way.
- Not the bot's to fix, same as in a terminal: gbrain (PGLite) serves ONE claude process machine-wide —
  a second session's gbrain MCP fails "Connection closed"; github MCP reads `gh auth token` from the
  desktop keyring, which is locked after a reboot until the desktop login; figma needs the desktop app.
- Remote Control chat children run with auto permission mode unless `CLAUDE_CMD` pins
  `--permission-mode` (settings.json `defaultMode` is ignored for them). `.env` pins
  `bypassPermissions` (user decision 2026-09-27: phone chats behave like the terminal). They also get a
  server-sent system prompt that wrongly says they run in a cloud container.
- `sessions.stop` must wait for the `claude remote-control` process ITSELF (pane pid), not just its
  children. claude reads Ctrl-C as a key (raw mode) → ends its chats (≤30 s grace), stop-work + mark
  offline API calls → exits (~40 s worst case). SIGTERM does the same (no-op if already stopping); the
  tmux kill-session's SIGHUP exits at ONCE, before the offline call — that left chats online (fixed
  2026-09-27). Standalone remote-control never archives on Ctrl-C (keeps them for `--continue`) —
  offline, not gone. A dead pane's pid is never signalled (may be reused); pids are matched by start time.
- tmux reads the start folder (`new-session -c`) as a format. It is passed with `#`→`##` and a trailing `/` only so that a
  folder named `#(cmd)` does not run cmd and one ending in `;` is not split as a command separator. `##` does not help against a
  style (`#[…]`) in a folder name: tmux takes the home folder then. What brings claude into the folder is `env -C` in front of it.
- tmux 3.2a (girni) often leaves `#{pane_dead_status}` empty after a program has ended: `login_pane.outcome` looks again before
  it calls a login failed.
- The display of a terminal comes from the desktop that he is logged in to: on Wayland from `$XDG_RUNTIME_DIR/wayland-0`, on X11
  (girni) from `$XDG_RUNTIME_DIR/gdm/Xauthority` and the first X socket of his own (`terminal_env._display`).
- `claude remote-control` without `--spawn` stops at an interactive "same-dir or worktree?" prompt
  the first time per project — keep `--spawn same-dir` in `CLAUDE_CMD`.
- Do NOT pass `--no-create-session-in-dir` (user wants a chat ready on start, 2026-09-27). With the
  default the server pre-creates one chat session in the folder. Trade-off per the Remote Control docs:
  Stop no longer archives that chat — it stays in the app list (not answering), and tapping the same
  folder again within ~4 h brings the old chat(s) back instead of a fresh one. Archive them in the app
  if unwanted.
- Trust is per exact folder in `~/.claude.json` (a trusted parent does NOT count). Tapping a folder =
  trusting it: the bot pre-trusts every folder before starting it (`sessions.trust`: adds/sets
  `projects[<path>].hasTrustDialogAccepted`, atomic write, re-read to verify, never overwrites an
  unparseable file) — the resumed TUI's trust dialog can't be answered any other way. Since claude
  2.1.294 `remote-control` in an untrusted folder no longer exits 1 "Workspace not trusted": it waits at
  `Trust <dir>? [y/N]` forever (before 2026-10-08 that left the bot at "Starting…" for 30 s, then
  "No link printed yet" with the pane stuck, and every later tap "Already running"). `wait_for_url`
  answers `y` when that prompt is the pane's LAST line (never a prompt quoted in a resumed chat's
  history). claude rejects an answer that comes "too quickly after the question" and re-asks; the 0.5 s
  poll answers the re-ask (~4 s total). Any early exit is shown in Telegram with the pane's error text.
- A chat started under another login (e.g. resumed after a 🔑 account switch) stops at two claude pickers
  before Remote Control starts (2.1.339): "This session belongs to another account" (❯ Exit Claude Code /
  Change login / Copy to `<current login>` and continue), then "Copy this session to `<login>`?" (Continue /
  ❯ Go Back). Before 2026-12-08 both showed as "no link" with the picker on screen. `sessions.PICKERS` maps
  each title to the option to pick; `picker_key` sends one key per poll (Up / Down toward it, Enter on it),
  only while the "enter to confirm" footer (its case differs between versions) is the pane's LAST line; since
  2.1.356 the copy opens without Remote Control, so `wait_for_url` types `/remote-control` into it (without a name: that is sent as a message) and shuts the window with the link. It gives up on an unknown layout (the
  screen then shows in Telegram as before). Real run: Down, Down, Enter, Up, Enter in ~4 s. The copy runs on
  the current login and shares the chat history with it; the original stays with the account that started
  it; never Exit, Change login or Go Back. A new claude picker: add its title and option to `PICKERS`.
- Every start logs one journal line (`new|resume <folder> → <link|no link|exited|stopped> in Ns`, plus
  the pane tail when there is no link); Stop logs `stopped <name> in Ns`. A start with no link after
  `URL_WAIT` (30 s) shows the pane's screen in Telegram instead of a bare "no link".
- Phone chats run at the effort in `settings.json` (`effortLevel`, xhigh as of 2026-10-08): Opus 5.5 at
  xhigh can think 1–2 min before its first output on a big prompt, which reads as "the chat doesn't
  respond". `claude remote-control` rejects `--effort`; claude reads `CLAUDE_CODE_EFFORT_LEVEL` from env.
- Resumed chats run the interactive TUI, which exits only on a SECOND Ctrl-C ("press again to exit"):
  `start(interactive=True)` sets tmux option `@interactive`, and `stop` then sends two Ctrl-C 0.3 s
  apart (one Ctrl-C = sits out GRACE, then SIGTERM, ~60 s). The standalone server gets ONE Ctrl-C.
- `claude --resume` first redraws the old chat, which may quote claude.ai/code links: resumed sessions
  take the link only from the `/remote-control is active · … <url>` status line (`RC_URL_RE`, last match).
  A resumed chat keeps its old remote session URL.
- Resume only derives flags from `CLAUDE_CMD`: a server-only flag added there (`--capacity`,
  `--no-create-session-in-dir` …) must also be dropped in `projects.resume_cmd`, or resumes fail to start.
- "Stop it" (`y`), "Stop them" after an account switch (`so`), "Take it off" the list (`xf`) and the buttons of
  Docketrun Assist that change a PC carry a one-time mark (`marks.py`): it works once, for 60 s, in memory only, so
  after a restart or on another PC they only ask again. Under a message of `vpc-root` they act at once, except the two
  that shut a door for him too.
- With three or more PCs a PC that stands by looks only after two answers in a row with something pending (`listen_stand.py`); the second is
  asked after 0.4 s, not after 4 s, or every tap for another PC would wait that much longer (`test_listen_sim.py` holds 6 s with three
  PCs and 7 s with five, over 8 seeds together).
- `whose.py` and `marks.py` decide before any handler runs: a request for another PC is never done here, whatever page it comes from.
- The `vpc:` handler, like `fg:`, stays ahead of the catch-all `on_button`.
- Remote Control phone chats are `entrypoint: "sdk-cli"` in transcripts, same as `claude -p` runs —
  so the chat list does not filter on entrypoint.
- `claude remote-control --help` does NOT print help — it starts a server; don't run it to check flags.
- tmux pane targets need a trailing colon (`=name:`) for `capture-pane`/`send-keys`; session
  commands take `=name`.
- `KillMode=process` is deliberate: the tmux server (daemonized, but in the service's cgroup) would be
  killed with every Claude session on each bot restart by the default (control-group). Side effect:
  "left-over process in control group" journal lines on every restart — expected.
- tmux names are capped at `rc-` + 58 chars (name clashes get `rc-<53>-<6 hex of path>`).
- tmux sessions do not survive a reboot (the bot does); ExecStop stops them cleanly (chats marked
  offline) when the system is going down; reopen the project from Telegram.
- Face Guard: the root daemon `face-guard` sends its own alerts through the Bot API with the same token and
  `fg:lock` / `fg:unlock` buttons; only the bot sees the taps (it owns getUpdates), so the `fg:` handler must
  stay registered ahead of the catch-all `on_button`. The daemon is a separate service: while it is down every
  Face Guard action answers "daemon unreachable" and nothing else in the bot is affected.
- Account switch (added 2026-10-31, so the user can change accounts from the phone when usage runs out):
  there is no logout step on purpose. `claude auth login` replaces `~/.claude/.credentials.json` only when the
  code exchange succeeds, so an abandoned or failed switch leaves the old account working; a separate logout
  from the phone would leave the PC logged out with no way back. The printed link uses the manual flow
  (`redirect_uri=platform.claude.com/oauth/code/callback`): the page shows a `<code>#<state>` to paste, which
  works from a phone (no localhost callback). The code is PKCE-bound to that one claude process, so it is
  useless once used or once the pane is gone. The waiting step is saved, so a code sent after a bot restart still
  reaches the pane; a tap on the panel gives the step up. Running sessions keep the old account (their Remote
  Control links belong to it): stop them (the result page offers it) and reopen with Resume; the
  Claude app on the phone must be logged in to the new account to see the new links. Verified 2026-10-31
  against claude 2.1.316: the link + `Paste code here if prompted >` prompt, and Ctrl-C leaves the
  credentials untouched; a real successful login was not run by the agent (needs the emailed code).
- Memory: each session runs its own full MCP server set (≈1.5–4 GB per session incl. hooks that spawn
  `claude --print`); no MemoryMax on the unit, so many parallel sessions can push the box into OOM.

## Up / down

- Parent: [`../CLAUDE.md`](../CLAUDE.md)
- Children: none
