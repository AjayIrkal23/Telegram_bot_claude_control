<!-- dox:child v1 -->
# `Telegram_bot_claude_control/` — Telegram → Claude Code Remote Control launcher

## What lives here

One Telegram bot for two PCs, **mercy** and **girni** (`docketrun@192.168.29.133`). The chat is **one panel**: a single
message that changes in place (`panel.py`). `/start` shows it fresh at the bottom and checks both PCs; only a PC that
answers gets a card and a button. Every page starts with the PC it is about and has a way back. No reply keyboard; the
"/" menu has `/start /projects /sessions /guard`.

It is written with python-telegram-bot 21 (venv `.venv`), lists the project folders of a PC and, on tap, offers New
session / Resume a chat. New starts `claude remote-control --spawn same-dir --name <folder>` in that folder inside a
detached tmux session; Resume lists the folder's past chats by title and runs `claude --resume <id>
--remote-control=<folder>` (the interactive TUI with Remote Control on). Either way the panel shows the claude.ai/code
link. Runs as an always-on **systemd system service** `claude-rc-bot` on both PCs, as the user of the PC: starts at boot
without a login, restarts on crash.

**Two PCs, one listener.** Telegram gives a bot's messages to one listener only. mercy (the first name in `PCS`) listens; every
10 s it touches `~/.cache/claude-rc-bot.lead` on girni through ssh, and girni listens only while that file is older than 35 s
(`lead.py`). So girni needs no access to mercy, and mercy's changing address does not matter. mercy runs an action on girni as
`python agent.py` through ssh: one JSON request, one JSON answer, only the functions in `agent.OPS` (`pcs.py`).

**Files.** What he sends to the bot goes into a folder of the PC he taps ("From Telegram" until he allows another in the app); files of a
PC come into the chat only while he allows that in the app Docketrun Assist (`vpc/`), for an hour at most.

How the chat looks and words things, and what the owner sent back: [`DESIGN.md`](DESIGN.md).

## Key files

| File | Role |
|------|------|
| `agent.py` | every action of one PC as plain JSON in and out; called directly for the own PC, through ssh for the other. A new action goes here and into `OPS`. `mark(name)` is the short hash a button carries; `find` / `session` look it up again, `stop_older(before)` stops what ran before an account switch |
| `pcs.py`, `lead.py` | the PCs (`PCS`, `PC_NAME` in `.env`) and the ssh call, `Offline` when nobody answers; who listens to Telegram. `lead.run` calls `post_init` itself (the "/" menu, files that wait). Before mercy listens, `keep_files` reads what was sent while nobody did: files go on to the handlers, old taps and commands are dropped |
| `bot.py` | the router: `ROUTES` maps the kind of a button to a page; commands, typed words (login step, else search on the PC he is on; his message is removed), `guarded()` turns Offline and errors into pages. `allowed()` is the first line of every handler |
| `panel.py` | the one message: `Screen` (only the newest request may draw), one popup per tap, flood waits, "not modified", a new panel when the old one cannot be edited, notes beside the panel, the saved state `~/.cache/claude-rc-bot.panel.json` (panel id, PC, half-done login) |
| `views.py`, `project_views.py`, `session_views.py`, `login_views.py` | every page as `(HTML, button rows)`, pure functions, no I/O. Symbols ● ○ ◐ ✓ ✕ ‹ ↻; blue = the next step, green = ready to open, red = ends something |
| `home_ui.py`, `project_ui.py`, `session_ui.py`, `account_ui.py`, `github_ui.py`, `guard_ui.py` | the flows: fetch from the PC, draw. `session_ui` joins a second tap onto the start / stop already running |
| `guard_ui.py` | mercy only (`FACE_GUARD_URL` is empty on girni). The panel page and the daemon's alerts share `fg:lock` / `fg:unlock` / `fg:status`; only the panel keyboard has a way back (`m:<PC>`), which is how the two are told apart. `on_guard_button` is registered BEFORE `on_button` (first match wins): an alert is edited (a photo alert gets a new status message; daemon down → one line), the learning photo's `fg:ok:<12 hex>` / `fg:no:<id>` approve or forget and drop the buttons; anything not matching the full regex is ignored, so no path is built from junk |
| `files_ui.py`, `files_kept.py` | files he sends: `take` gathers what comes within 2 s into one question, `ask` draws it, `put` brings them in the background, `wake` goes on after a start. The questions lie in `~/.cache/claude-rc-bot.files.json`; girni gets a copy of mercy's |
| `files_out_ui.py`, `files_views.py`, `assist.py` | files of a PC for the chat (the agent of the app decides at each request); the pages; the address of the app |
| `chatfiles.py` | what a PC does with files: `targets`, `receive` (limits, never over a file, the same file of the same message only once), `send_files`; the book of what went through, `~/.cache/claude-rc-bot.went.json`. Uses `vpc/common/files` (names, saving, the Bot API over urllib) |
| `github.py`, `github_ui.py` | `gh auth login` in tmux session `auth-github`; the page has the one-time code with a copy button and changes when he has entered it. A login that nobody finishes ends by itself after `WAITS` (16 min; that of claude after an hour) |
| `deploy.sh`, `requirements.txt` | brings girni to the state of this folder and restarts both bots |
| `account.py` | `claude auth login` in tmux session `auth-login` (bot socket; not `rc-*`, so `list_sessions`/`stop_all` never see it): `start(email)` ends an unfinished one (`sessions.end`), runs `sh -c 'BROWSER=true timeout … claude auth login --email <q> && claude auth status --text'` in `in_login_shell` with `remain-on-exit`, returns the `LINK_RE` link via `wait_for_url`; `submit(code, seen)` = `gone` without typing only when both are so (`outdated`): a newer login than the one the sender had `seen` waits (begun in the chat or in the app), and the code's `#<state>` is not that of its link. A state that merely differs is typed: nobody has seen yet that claude's page gives it back, and a wrong guess would lock him out of every login. Else `send-keys -l -- <code>` + Enter, polls `#{pane_dead} #{pane_dead_status}` ≤30 s → `ok`/`failed`/`pending`/`gone`; `screen()` = pane tail minus the link; `current()` = `~/.claude.json` `oauthAccount` email (+ `planDisplayName`) |
| `face_guard.py` | client for the face-guard daemon (`FACE_GUARD_URL`, default `http://127.0.0.1:8765`, spec `~/CODE_FILES/face_detect/plan-2026-10-08-face-guard.md`): `call(method, path)` = `httpx.AsyncClient`, 5 s timeout, header `X-Face-Guard: 1`; connect/timeout/HTTP-error/non-JSON → `Unreachable(reason)`; `status_text` renders state, reason, since (local time), paused-until, camera, seen faces |
| `history.py` | `list_chats(folder)`: `~/.claude/projects/<path, non-alnum→'-'>/*.jsonl`, newest first, max 50; skips files with no prompt and other folders whose path encodes the same (`cwd` check); title = customTitle > agentName > aiTitle > summary > first prompt |
| `projects.py` | `list_projects` (visible dirs only), `resolve_project` (direct child of root only — no `..`/slash/symlink escape) |
| `sessions.py` | tmux on its own socket `-L claude-rc`: `in_login_shell` (terminal-identical env, see Gotchas), `start` (reuses a live session per folder, replaces a dead one, `remain-on-exit on`, duplicate/name-clash safe), `list_sessions`, `links` (of all sessions with one look: the app asks every 5 s), `find`, `wait_for_url` (also answers remote-control's `Trust …? [y/N]`), `output`/`tail`, `trust`, `stop` (Ctrl-C → wait ≤`GRACE` 60 s for the pane process + descendants → SIGTERM survivors → wait ≤15 s → kill-session; chat and app are two processes, so a lock file beside the tmux socket makes the second one wait, and the tmux option `@stopping` keeps the moment of the Ctrl-C: the list shows it, and whoever goes on after a stop that died sends no second one), `end` (a login, at once and with all it started), `clear` (only sessions that have ended; a button "Clear" never goes through `stop`, which would end one that runs again), `stop_all`; `python sessions.py shutdown` = the unit's ExecStop |
| `test_stopping.py`, `test_left.py`, `leftovers.py` | one session stopped from two processes; what a login and a test run leave behind, counted in `/proc`; `leftovers.guard` ends the tmux server of a test run that was killed |
| `test_core.py`, `test_pcs.py`, `test_agent.py` | pytest: real tmux with fake commands on a per-run socket (never `claude-rc`), nasty folder names, stop semantics, env/secrets, trust races, Claude and GitHub login against fake `claude` / `gh`, ssh and who listens |
| `test_panel.py`, `test_flows.py`, `test_sessions_ui.py`, `test_logins.py`, `test_github_ui.py`, `test_guard.py` | the chat, driven by button labels against `fakechat.py` (a chat that refuses what Telegram refuses). `conftest.py` gives every test its own tmux socket and panel state file |
| `test_send_ui.py`, `test_send_again_ui.py`, `test_send_out_ui.py`, `test_chatfiles.py`, `test_lead_files.py` | files: into a PC, when something breaks, out of a PC (all three with the PCs of `fakefiles.py`), the disk and a Bot API of the test's own, what was sent while the bot was down |
| `claude-rc-bot.service` | system unit — source of the copy installed with `sudo install -m 644 claude-rc-bot.service /etc/systemd/system/` (re-copy + `sudo systemctl daemon-reload` after editing it); `Restart=always`, `KillMode=process`, `ExecStop` (stops sessions cleanly only when the system is shutting down), `OOMPolicy=continue` |
| `.env` (0600, gitignored) | `TELEGRAM_BOT_TOKEN`, `ALLOWED_USER_IDS`, `DENY_TEXT`, `PROJECTS_ROOT`, `CLAUDE_CMD`, optional `FACE_GUARD_URL` — template `.env.example` |

## Ops

- Status / logs: `systemctl status claude-rc-bot` · `journalctl -u claude-rc-bot -f`
- After editing code: `./deploy.sh` (both PCs; open Claude sessions survive). After editing `.env`: restart the service of that PC.
- First setup of a PC: tmux, Claude Code, this folder, `python3 -m venv .venv` and `requirements.txt`, `.env` (0600) with its `PC_NAME`, the unit with
  its user and paths. girni: folder `~/Documents/CODE_FILES/Telegram_bot_claude_control`, projects in `~/Documents/CODE_FILES` and `~/Documents`.
- See the sessions yourself: `tmux -L claude-rc ls` · attach `tmux -L claude-rc attach -t rc-<name>`.
- Tests: `.venv/bin/python -m pytest -q test_*.py` (those below `vpc/` have a venv of their own); run them on girni too, its tmux (3.2a), Python (3.10) and shell (bash) differ.
  `conftest.py` sets `CLAUDE_RC_SOCKET` before anything imports `sessions`, and has to stay the first to do so: it ends that server after every test, and on `claude-rc` that would end every real session.

## Gotchas

- girni's tmux 3.2a: `pane_start_path` does not exist (`@folder` is ours), without `-u` it prints `_` for tabs and special characters when the
  caller has no UTF-8 locale, and it leaves ended processes uncollected, which `_started` counts as gone.
- GitHub: never copy a token to the other PC and never call `gh auth logout`; since gh 2.107 it revokes the token on GitHub for everybody who has it
  (2026-12-23). The token lies in gh's file, not in the keyring, which is locked after a restart until somebody logs in at the screen.
- Nothing behind a button lives in memory: its data is `<kind>:<PC name>:<mark>` (≤ 64 bytes), so it works after a
  restart and on the other listener, and never acts on another PC or folder than the button says. Never put a list
  position or a PC index into it.
- python-telegram-bot 21.11.1 knows no button `style`; it goes through `api_kwargs`. Button icons need a Premium owner.
  `<tg-time>` (date and time written by his app) is plain HTML.
- A tap may be answered once: `Screen.toast` holds that rule. Bots delete messages only within 48 hours, so an older
  panel loses its buttons instead. A reply keyboard can only be removed by sending a message.
- After a takeover by the other listener, a panel of the first one stays in the chat until removed by hand (each PC
  keeps its own panel id). Its buttons still work.
- `agent.py` imports `chatfiles.py`, and that `vpc.common`: without `vpc/__init__.py` and `vpc/common/` in this folder the bot does not start, on either PC.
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
- tmux expands `#(…)` in `new-session -c`: start dirs are passed with `#`→`##` and a trailing `/`
  (else a folder named `#(cmd)` runs cmd, and one ending in `;` is split as a tmux command separator).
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
  `--no-create-session-in-dir` …) must also be dropped in `resume_cmd`, or resumes fail to start.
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
  `fg:lock` / `fg:unlock` buttons; only this bot sees the taps (it owns getUpdates), so the `fg:` handler must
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
