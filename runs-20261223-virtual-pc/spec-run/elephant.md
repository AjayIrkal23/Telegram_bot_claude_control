# Memory of the specification writer (run folder of the workflow `spec`)

## For `adding-a-pc.md`: facts read on 23 Dec, 13:57 to 14:01 (the file itself is not written yet)

Bot API 10.5 (22 November 2026), its documentation and the source of Telegram's own server (`tdlib/telegram-bot-api`, `Client.cpp`, version 10.5); that the cloud runs the same code is likely, not proven.

- Two that poll: the **newer** `getUpdates` wins, the older one that waits gets 409 "terminated by other getUpdates request"; at most one 409 in 3 s, the others come 3 s late. This only when nothing waits: with updates in the queue both get an answer, **the same updates**, because one is gone only after a request with a higher
  `offset`. So a repeat after a takeover is normal. With a webhook set every `getUpdates` gets 409.
- An update keeps its `update_id`; after a week without any, the next number is random. Messages wait 24 hours, **taps on buttons 150 seconds** (source, not documented). Longest wait of a poll: 50 s.
- `getWebhookInfo.pending_update_count` counts what nobody has fetched yet and disturbs no listener (source): a PC that stands by can see that nobody listens.
- Answers of `api.telegram.org` carry a `Date` header: a time that does not depend on the PC's clock.
- Managed bots (9.6, 10.0): a bot can have a new bot made by a link and fetch or replace its token; whoever holds the managing bot's token then holds all of them.
- Since 20 July 2026 a Mini App may use Telegram's methods only from its own domain (10.2). `setMySettings` is new in 10.5.
- `lead.py` today: the first PC tells the others through ssh; `pcs.py`: ssh with `python agent.py`.

## The visual check (23 Dec, 14:09 to 14:14)

**Where:** new `visual-check.md`; P22 (Opus) after P12 and before P18, so that the machines do not run an app that is changed for its looks afterwards; test-machines.md 3 and 7; tests.md 1; SPEC.md 2 (row 34), 11, 13 (decision 18), entry P22; briefs of P12, P18, P19. No message to a builder: none of them has started.

- **The list comes from the code**, not from scenes that somebody remembered: every `on…` property in the page (1,343 in 260 files), every place that makes a button in the bot (81). Tried in a build of its own: a JSX runtime that wraps the functions names the place that nobody pressed. Tried on three controls, not on the whole app.
- **Planted faults** in each pack, and the words that the looker has to copy out of the picture: otherwise "ok" costs nothing and proves nothing.
- **A verdict belongs to the pixels**, so after a repair only what looks different is looked at again.
- About 1,300 sheets, calculated, not counted. The lead starts the lookers (`qa-verifier`, 30 sheets each, six at once), because a builder cannot start agents.
- Real Telegram Web and Desktop are possible in Telegram's test environment (documented); it needs an account there, so it is decision 18.

## Web login with name and password (23 Dec, 14:01 to 14:08)

**Where:** contracts 25 (whole), 5.1, 5.4, 5.5, 7 (row `L`), 8, 9, 10.3 (`vpc.login.*`), 16, 2 (three switches); ui-shell.md 4.4; security.md 1, 2, 3, 8; tests.md scenarios 25 and 26 and section 4; SPEC.md 2 (row 33), 4, 13 (decision 17), entry P21. A package of its own, P21 (Opus), because one rule (who may
look) goes through vpc-root, agent and page, and P2, P4 and P6 have handed in. It waits for P0, P2, P4, P6 and P13; P17 and P12 wait for it, so the login page gets the design pass too.

### Message to P0 (word for word)

"Contracts 10.3 and 16 have grown for the web login (contracts 25, P21). `test_common_registry_doc.py` is red until this one new file is in; with it 49 pass in a copy. Topics and pages stay. The verbs are P21's.

`vpc/common/actions/login.py`:

```python
"""The web login (contracts 25): one name and one password, on a PC that is his alone."""
from . import action as a

_WORDS = "password username browser sign in web"
_HOST = {"host": "str(100)"}

ACTIONS = [
    a("vpc.login.get", "U/R", "Web login", "app", words=_WORDS, log=False),
    a("vpc.login.set", "D/R", "Set the web login", "app", words=_WORDS, ask="hold", after="Web login set.",
      before="Use this name and password at the address of {pc}? Browsers that signed in before have to sign in "
             "again."),
    a("vpc.login.off", "U/R", "Switch the web login off", "app", words=_WORDS, ask="hold", after="Web login off.",
      before="Switch the web login off? Browsers that came in with the password are signed out."),
    a("vpc.login.control", "D/R", "How a new browser gets control", "app", {"way": "enum(phone|pin)"}, _WORDS,
      ask="hold", before="Change how a new browser gets control of {pc}?"),
    a("vpc.login.trust", "D/R", "Take part in the web login of another PC", "app",
      _HOST | {"key": "str(88)", "on": "bool"}, _WORDS, ask="hold",
      before="Let browsers that signed in at {host} look at {pc}? To control it they still need the PIN of {pc}."),
    a("vpc.login.show", "R/R", "Show another PC after the web login", "app", _HOST | {"root_pub": "str(88)?"}, _WORDS),
]
```"

### Message to P2, P4 and P6 (the same for each, word for word)

"The web login (contracts 25) is built by a package of its own, P21, after you have handed in everything that is still open with you (P2 and P4: the repairs of the security review; P6: the new look and the kit). It then takes over a few lines in your files: P2 `vpc/root/auth/**`, `ops.py`, `notices.py`, `cli.py`,
`config.py`, `store.py`; P4 `vpc/agent/handshake.py`, `session.py`, `ctl.py`; P6 `vpc/web/src/core/**`. Build nothing of it yourself, say in your report when you are done, and change these files afterwards only after asking the lead."

P12, P17: in their briefs. P13 is not touched. P1: nothing; the door passes the same socket.

### Decided, with the reason

- **The account lies on mercy alone; the others take a pass signed by mercy**, one hour long. A value derived for each PC, or OPAQUE, would leave girni something on which its own graphics card can try passwords, and a new password would have to reach every PC.
- **No password field on girni's page, ever**: whoever has girni's login can change that page, and no protocol helps against a page that reads the keyboard.
- **Look at once, control after the phone, once for each browser.** The lead's reading was the PIN alone, and asked for a serious reason against it: name, password and PIN are all typed, so one page that looks like ours gets all three, and that is root from anywhere, for good. It is one switch (`web_control`), decision 17.
- **12 characters** and a list of 31,144 known ones, not NIST's 15 for a password that stands alone: it opens only "look", the hash lies on mercy only, and strangers have 300 tries a day in all.
- **Known places and browsers have tries of their own**, so strangers can close the password only for unknown places, and never code and number.
- `config.json` still names hosts and PCs to whoever asks for the file, as before (the page needs them to connect, and the certificates name the hosts publicly); the page shows none of it.

### Proven, and not

Registry in a copy: 49 passed. scrypt with these numbers: 0.47 s here, while others built. The list: counted, 215 KB packed. NIST SP 800-63B-4 and the advice for login forms were read.
Not proven: that Chrome's and the phone's password managers offer to keep a login that goes through a WebSocket (tests.md 4, by hand).

## The editor, the terminal, and the system of a PC (23 Dec, 09:05 to 09:21)

**Where:** editor = new `ui-code.md`, contracts 23, 10.3 "Code", 10.4 (`code_files`, `git`), 17 ("A page inside a tab"), P20. Terminal as a place to work = `ui-terminal-files.md` 1, P8. System of a PC = contracts 24, 2, 5.1, 17. Edge of the mouse area = the
lead's text in `ui-screen.md` 2, now also in P7's brief, tests.md scenario 24 and test-machines.md 3 (rows of what only the page does). security.md rules 18 and 19 with two lines of the checklist. tests.md scenarios 22 to 24. SPEC.md 2 (rows 28 to 32), 4, 7, 9, 12, 14, the
entries. ui-shell.md 1 no longer points to the theme that he rejected: only the logo of `design/`, the rest from `design2/`.

PACKAGES.json: 21 entries, `pieces.py packages` has no note; P17 and P12 wait for P20. P20 and P15 run side by side after P8 and share no file. **P8 has become larger and touches the point he complained about, so its goal now names its race conditions and the hook gives it Opus.**

### Message to P0 (word for word)

"Contracts 10.3, 10.4, 16, 2, 23 and 24 have grown for the editor (P20), for P8 and for PCs with another system. `test_common_registry_doc.py` is red in three tests until this is in; with exactly the first three points it is green (48 passed in a copy).

1. New file `vpc/common/actions/code.py`:

```python
"""The editor: open, save, names, search and differences of a project (contracts 23)."""
from . import action as a

_PATH = {"path": "path"}

ACTIONS = [
    a("code.open", "U/A", "Open in the editor", "files", _PATH, "code edit project", log=False),
    a("code.save", "U/A", "Save from the editor", "files", _PATH | {"text": "str(2097152)", "sha256": "str(64)"},
      "code edit write"),
    a("code.names", "U/A", "Files of a project", "files", {"root": "path"}, "code find", log=False),
    a("code.search", "U/A", "Search in a project", "files",
      {"root": "path", "q": "str(200)", "case": "bool", "word": "bool", "regex": "bool", "only": "list(str,10)"},
      "code find grep", job=True, log=False),
    a("code.diff", "U/A", "What changed in a file", "files", _PATH | {"base": "enum(head|index)"}, "code git diff",
      log=False),
]
```

2. In `vpc/common/actions/files.py`, before `files.preview`: `a("files.places", "U/A", "Places", "files", words="home downloads drives", log=False),` and `"places"` into `_NOT_AS_ROOT`.
3. `registry.TOPICS`: `"code_files": "U", "git": "U"`. `PAGES` stays as it is.
4. `vpc/pcs.json`: `"system": "linux"` in both entries, after `host`. An entry without it counts as linux.
5. `vpc/common/files/change.py`: `write(path, text, sha256, limit=LIMIT)`; both comparisons, the `pread` and the two texts use `limit` ("256 KiB", "2 MiB"). `files.write` and `rfiles.write` stay at 256 KiB.
6. `vpc/common/mask.py`: `holds_secret(text: str) -> bool`, true for a private key (`-----BEGIN … KEY`), a token of Telegram, or a run that `_looks_like_one` accepts. Tests: one of each, and false for a page of TypeScript that has a variable `password` and for a commit id.

The handlers are P20's (`code.*`, both topics) and P8's (`files.places`). The check of paths for Windows is not wanted now."

### Message to P4 (word for word)

"Contracts 5.1 and 24, two additions to `ready` in `vpc/agent/handshake.py`: `pc.system`, `"windows"` when `sys.platform` is `win32`, else `"linux"`, beside `pc.os`, which stays the text to read; and `pages`, `list(registry.PAGES)`. One assertion for each in
`test_agent_core_login.py`. Nothing else changes."

### Message to P6 (word for word)

"The editor (P20) needs these packages, exactly pinned in `dependencies`, and nobody but you may add them. Nothing for the terminal: inside tmux the scrollback of xterm.js stays empty, so there is no search addon.

```
"@codemirror/autocomplete": "6.20.4",
"@codemirror/commands": "6.11.2",
"@codemirror/lang-css": "6.3.1",
"@codemirror/lang-go": "6.0.1",
"@codemirror/lang-html": "6.4.12",
"@codemirror/lang-javascript": "6.2.5",
"@codemirror/lang-json": "6.0.2",
"@codemirror/lang-markdown": "6.5.3",
"@codemirror/lang-python": "6.2.1",
"@codemirror/lang-sql": "6.10.0",
"@codemirror/lang-yaml": "6.1.4",
"@codemirror/language": "6.13.1",
"@codemirror/legacy-modes": "6.5.5",
"@codemirror/merge": "6.13.0",
"@codemirror/search": "6.7.3",
"@codemirror/state": "6.7.6",
"@codemirror/view": "6.44.3",
"@lezer/highlight": "1.2.5"
```

`view` is 6.44.3 on purpose: 6.44.4 was one day old. There must be only one copy of `state`, `view` and `@lezer/common` afterwards (`npm ls @codemirror/state @codemirror/view @lezer/common`), or the editor does not work. All are MIT, by one author, 0 known holes on 23 December. As long as
no area imports them, the size of the build does not change.

Then five small things in the core, all additions (contracts 17, 23.4 and 24):

1. **A page inside a tab.** In `PcPage.tsx`, for the four tabs: first the area with `tab === path[0] && id === path[1]` and `id !== tab`, with `rest = path.slice(2)`; else as today. Test: `['mercy', 'files', 'code', '/x']` opens the area `code` with `['/x']`, `['mercy', 'files', '/x']` the tab Files.
2. **`core/system.ts`** with `SystemWords` as in contracts 24, for `linux` and `windows`, and `useSystem(pc?)`, both exported from `core/index.ts`; `Pc.system` in `types/pc.ts` (missing: `linux`; after `ready` its `pc.system` counts). The words that you have written yourself come from there:
   the tab in `tabs.tsx`, `PcCard.tsx`, the help in `useKeys.ts`, `sudo vpc pair` in `Connect.tsx`. Tests of `path` for `/home/x/a b`, `C:\Users\x` and `\\server\share\x`.
3. **`pages` of `ready`**: a page that is not in it is absent in `SettingsList`, `PcPage`, the search and `?view=`; without `pages` all are there. What is there and lacks a cap stays grey with its reason, as you have it.
4. **For tests**: `renderArea`, `FakePc` and `stage.mjs` take `system` and `pages`.
5. **Drafts**: where you drop the keys of a device that a PC no longer knows, also `indexedDB.deleteDatabase('vpc-drafts-' + pc)`.

`KIT.md` gets two sentences: words of the system from `useSystem`, and a button only when `useSession().actions.has(id)`."

**Nobody else at work is touched**: P1, P2, P3, P5 and P16 change nothing. P7, P8, P11, P12, P14, P17 and P18 have not started and find theirs in their briefs. None of the three messages is work for more than an hour, so nothing of the order about Windows was left out for that reason; left to the
Windows specification is what belongs to the program on that PC (contracts 24, last paragraph).

### Decided, with the reason

- **CodeMirror 6, not Monaco**: Monaco does not support phones by its own word, and is several megabytes. Tried here under our content policy: 155 KB packed for the editor, 1 to 33 KB for a language, 3 ms a key, also at 8 MB of text.
- **`system`, not `os`**: `ready.pc.os` is already the text "Ubuntu 26.04", which "This app" shows. One name for two things would have been read wrongly.
- **2 MiB for the editor, 256 KiB stay for everything else**: 158 of his 96,227 text files lie between the two, 21 above. The channel takes 4 MiB from the browser, and escaping can double a text.
- **One search in Python for all PCs** in place of `rg`, `git grep` and `grep`: 1.3 s for 150 MB, the same rows everywhere, one kind of expression. girni has no `rg`.
- **Prompts are found by the page** in the history: tmux 3.2a has no marks, 3.6 needs an escape sequence that his shell would have to print, and that means his files.
- **git reads with the repository's own programs switched off**: a trial repository started two programs through `git status`, and one through `git cat-file` of the index.
- **Drafts are not encrypted**: a key beside them on the same device protects nothing; secret files are left out by the PC's word.
- **No refusal of saved commands with a password in them**: the page cannot judge it, and the mask on the PC is not made to say no. The sheet says that they are kept as plain text.
- **`pages` in `ready` and not a list in the page**: a Windows PC then says itself what it has.

### Proven, and not

Proven in small runs (nothing above 0.6 GB): the editor in Chrome 159 with a simulated phone, thirteen languages, comparison, 256 KB to 8 MB; ESC CR, Shift+Tab and pastes through tmux 3.6; that tmux turns a CSI-u Shift+Enter into Enter; the rule for prompts on real output of zsh with starship and bash and on
two written samples; git's status, names and differences with times; the programs of a repository; the rule for secret files over 27,000 files (81 marked); the registry in a copy (48 passed); `pieces.py packages`.
Not proven: CodeMirror under a real finger and a real phone keyboard, on an iPhone at all; Claude Code itself in the app's terminal; two WebGL terminals side by side on one page; tmux 3.2a, 3.4 and 3.7b for keys and pastes; git 2.34.

## Four orders in one text (23 Dec, 08:15 to about 08:45): name, Claude in the app, every function on every Ubuntu, files everywhere with the phone layout

**Where:** the name in contracts 1 and every text; P14 = contracts 21, `ui-claude.md`; P15 and P16 = contracts 22, 20.1 and 20.2 (`share_target`), `ui-transfer.md`; P17 = design pass, ui-shell.md 1 (the design files win) and
2.1 (phone layout, `fit.mjs`); P18 and P19 = `test-machines.md`. SPEC.md 2 (rows 21 to 27), 4, 7, 9, 11, 12, 13, the entries. `install.md` 1 (packages of a fresh Ubuntu, bot's modules, `bot` in `agent.json`, drop-in), 3. tests.md 2,
scenarios 18 to 21. PACKAGES.json: 20 entries; `pieces.py packages` makes the waves P3 P5 P7 P8 P13 P16 · P9 P10 P11 P14 P15 · P17 · P12 · P18 · P19. Decisions 17 and 18 are answered and gone.

### What the present builders still have to do (state of the working copy at 08:39)

**P0**: "Contracts 10.3, 10.4 and 17 have grown for P14 to P16; `test_common_registry_doc.py` is red in four tests until this is in. With exactly these additions it is green (48 passed in a copy). `registry.TOPICS`:
`"claude": "U", "claude_session": "U", "transfers": "U"`. `registry.PAGES`: `"claude"` after `"about"`. Two new files:

`vpc/common/actions/claude.py`

```python
"""Claude and GitHub (contracts 21): the bot's own functions, once for the chat and once for the app."""
from . import action as a

_ON = ("claude",)
_KEY = {"key": "str(10)"}
_LOGIN = "Log {pc} in to another Claude account? The present login stays until the new one works."

ACTIONS = [
    a("claude.projects", "U/A", "Claude projects", "claude", words="folders code repository", needs=_ON, log=False),
    a("claude.project", "U/A", "A Claude project and its chats", "claude", {"name": "str(300)"}, words="history resume",
      needs=_ON, log=False),
    a("claude.open", "U/A", "Start Claude in a project", "claude", {"name": "str(300)", "chat": "str(64)?"},
      words="new session resume chat remote control", needs=_ON, job=True),
    a("claude.stop", "U/A", "Stop a Claude session", "claude", _KEY, words="end quit chat", ask="tap",
      before="Stop Claude in {name} on {pc}? Its chats end, which can take a minute.", needs=_ON, job=True),
    a("claude.clear", "U/A", "Clear an ended Claude session", "claude", _KEY, words="remove list", needs=_ON),
    a("claude.stop_older", "U/A", "Stop the sessions of the old Claude account", "claude", {"before": "int"},
      words="switch account", ask="tap", before="Stop the sessions that still use the old account? Their chats end.",
      needs=_ON, job=True),
    a("claude.account", "U/A", "Who is logged in to Claude and GitHub", "claude", words="login account plan user",
      needs=_ON, log=False),
    a("claude.login", "U/A", "Claude login", "claude", {"email": "str(200)"}, words="account switch sign in", ask="tap",
      before={"girni": f"{_LOGIN} Everybody who uses Claude on {{pc}} then works with it.", "*": _LOGIN}, needs=_ON),
    a("claude.login_code", "U/A", "The code of the Claude login", "claude", {"text": "str(1100)"}, words="sign in",
      needs=_ON),
    a("github.login", "U/A", "GitHub login", "claude", words="gh git account sign in", ask="tap",
      before="Log {pc} in to GitHub anew? The present login stays until the new one works.", needs=_ON),
    a("github.result", "U/A", "How the GitHub login stands", "claude", {"code": "str(9)"}, words="gh git",
      needs=_ON, log=False),
]
```

`vpc/common/actions/transfer.py`

```python
"""Files in both directions (contracts 22): what went through, and the chat."""
from . import action as a

ACTIONS = [
    a("files.room", "U/A", "Free room for files", "files", {"path": "path"}, words="disk space full", log=False),
    a("files.to_chat", "U/A", "Send files to the chat", "files", {"items": "list(path,50)"}, words="telegram share download",
      ask="tap", before="Send {n} files to your chat? Telegram keeps a copy of them.", job=True),
    a("transfers.cancel", "U/A", "Stop a transfer", "files", {"id": "str(16)"}, words="upload download cancel"),
    a("transfers.clear", "U/A", "Clear the list of transfers", "files", words="upload download history"),
    a("chat.folder", "U/A", "Folders for files from the chat", "files", {"path": "path", "on": "bool"},
      words="telegram save upload", ask="tap", ask_if={"on": True}, before="Let files from the chat be saved in {name}?"),
    a("vpc.chat.files", "D/R", "Let the chat take files", "files", {"minutes": "enum(5|15|60)"},
      words="telegram download allow", ask="hold",
      before="Let the chat list and take files of {pc} for {minutes} min? Whoever has your Telegram open can do it too."),
]
```"

**P2**: nothing more; `core.on_lock`, `core.push`, the ops and the name are in.

**P4**: "The app is called Docketrun Assist (contracts 1): use `protocol.APP_NAME` in the four texts below. Nothing else."

**P6**: "1. `vpc/web/scripts/fit.mjs [<area>…|all]` (ui-shell.md 2.1): every scene of `src/areas/<area>/scenes.mjs` at all sizes of the table there, with the keyboard, the safe areas and the root font at 130 %; it ends with an error that
names page, size and element. It goes on from your `look.mjs`; without an area it takes the core's own scenes, and the core passes it. 2. On a PC's card '⋯' the first row is 'Claude' and opens `go([pc, 'settings', 'claude'])`, when an
area with that id is loaded. 3. The page before connecting says 'Docketrun Assist' above the mark (ui-shell.md 4.1). 4. Colours, type and spacing only through the variables of `tokens.css`, type and spacing in `rem`, because the designer's
values come in there."

### Every text that changed with the name, old and new

| Of | Old | New | In the code |
|---|---|---|---|
| P0 | `Turn off virtual PC` (title of `vpc.off`) | `Turn off Docketrun Assist` | in |
| P0 | `Turn the virtual PC off on {pc}? The app no longer reaches {pc}; …` | `Turn Docketrun Assist off on {pc}? The app no longer reaches {pc}; …` | in |
| P0 | `The app itself hangs on this. Use 'Turn off virtual PC' under This app.` | `… Use 'Turn off Docketrun Assist' under This app.` | in |
| P2 | `The virtual PC's code on {pc} changed.` | `The code of Docketrun Assist on {pc} changed.` | in |
| P2 | `Notes of the virtual PC on {pc} were damaged (…)` | `Notes of Docketrun Assist on {pc} were damaged (…)` | in |
| P2 | `The virtual PC is turned off on {pc}.` | `Docketrun Assist is turned off on {pc}.` | in |
| P2 | `vpc status`: `virtual PC: on`; the desktop note of `vpc pair --screen` from `Virtual PC`; `vpc --help` | `Docketrun Assist: on`; from `Docketrun Assist`; the same | in |
| P4 | `This part of the virtual PC does not run on {pc}.` (`dispatch.py:91`, `topics.py:105`, `sockets.py:89`) | `This part of Docketrun Assist does not run on {pc}.` | **open** |
| P4 | `The virtual PC does not know this request.` (`ctl.py:64`) | `Docketrun Assist does not know this request.` | **open** |
| P6 | page titles `Virtual PC`, `mercy · Virtual PC`; passkey name `Virtual PC` | `Docketrun Assist`, `mercy · Docketrun Assist`; `Docketrun Assist` | in |
| P6 | manifest `name`, `short_name` `Virtual PC`; `apple-mobile-web-app-title` | `Docketrun Assist`, `Assist`; `Assist` | in |
| P6 | heading `Virtual PC` in Settings; `The virtual PC started`, `Virtual PC turned off`, `… on`; `If the virtual PC was installed anew there …`; row `Turn off virtual PC` | the same with `Docketrun Assist` | in |
| P6 | page before connecting: only `Connect this phone to mercy` | `Docketrun Assist` above it | **open** |
| P12, later | chat: menu button `Virtual PC`; `● virtual PC on`, `○ virtual PC off`; `✕ The virtual PC is not running on girni.`; `[Turn off virtual PC]`; `Turn the virtual PC off on mercy? …` | `Assist`; `● Assist on`, `○ Assist off`; `✕ Docketrun Assist is not running on girni.`; `[Turn off Docketrun Assist]`; `Turn Docketrun Assist off on mercy? …` | later |

### Decided, and what was rejected

- **P14 runs `agent.py` of the bot as a program**, exactly as mercy's bot does on girni: 0.05 s a call (measured), root-owned copies in `/opt/vpc`, no code of the bot's folder in the agent. Rejected: importing the modules (its environment and its
  faults inside the agent), asking the bot's service (then the app would need the bot).
- **tmux must not start inside vpc-agent's cgroup**: the first session starts the server for all, and a restart of the agent would end every Claude session. Hence `systemd-run --scope` for the three that may start it.
- **Out through the chat only with a yes in the app** (`vpc.chat.files`, `D`, an hour at most), in only into "From Telegram" until a folder was allowed in the app: a file in `~/.config/autostart` is a program.
- **No Bot API server of our own**: a bot belongs to one server at a time, so girni could not take over from mercy.
- **No transfer in the background** (Background Fetch exists in Chrome only and cannot go on at a byte with our one-time addresses); the PC keeps the part, and the queue goes on.
- **Machines: no test mode inside them.** Names, trust and time are bent from outside (hosts file, own authority, Pebble), so what runs is what he gets.
- 25.10 is out (its support ended in July 2026); "the newest between two LTS" is 26.10.

### Tried and measured (23 December)

- Versions of all four Ubuntus from Launchpad (table in test-machines.md 1). `mac80211_hwsim`, `hci_vhci` and `vkms` lie in the extra modules of the full kernel of all four, `btvirt` in `bluez-tests` (22.04) and `bluez-test-tools` (from 24.04), seen in
  Ubuntu's file lists.
- A cloud image of 24.04 with a `cidata` disk answers over ssh after 15 s; its small kernel has none of these modules. **The trial ended badly**: with 4 GB beside the builders the shared limit of Claude's commands (10 GB) was full, and at 08:32 the kernel
  ended the machine and two `node` processes of others (one had 2.4 GB). I stopped it for good. So a second monitor, the radio, Bluetooth and the desktop in a machine are **not** proven. The image lies in `~/.cache/vpc-machines/base/`; the disk of the trial is
  deleted, its script is `trial/run.sh`.
- Telegram's limits read in the documentation of Bot API 10.5; the share target and `navigator.share` in MDN's data.


## The app of its own: PWA, new versions, notifications (23 Dec, 07:55 to about 08:20, his order of 07:54)

Written into the specification: contracts 2, 4, 5.1, 7, 8, 10.3, 16, 17, 18 by additions, **19 and 20 new**; ui-shell.md 10 (whole), security.md 1, 3, 4 (rules 13 to 15), 6, 8;
install.md 1 (steps 1, 3, 9), tests.md 1, 2 (scenarios 16, 17), 4; SPEC.md 2, 4, 6, 7, 9, 10, 12, 14 and the entry P13. PACKAGES.json has 14 entries.

### Messages to the builders for P13 (all done by 08:39, kept for the review)

**P0 (or the lead, one file):** "Add `vpc/common/actions/push.py`, contracts 10.3 'Notifications on this device'. Until it is there `test_common_registry_doc.py` is red, because it reads the
live contracts; with exactly this file it is green (tried in a copy, 48 passed):

```python
"""Notifications on this device (contracts 19)."""
from . import action as a

_WORDS = "push notify alerts sound quiet hours"

ACTIONS = [
    a("push.get", "L/R", "Notifications on this device", "app", words=_WORDS, log=False),
    a("push.set", "U/R", "Choose the notifications on this device", "app",
      {"kinds": "list(str,10)", "quiet": "str(11)?"}, words=_WORDS),
    a("push.off", "U/R", "Stop the notifications on this device", "app", words=_WORDS),
    a("push.test", "U/R", "Send a test notification", "app", words=_WORDS, after="Sent."),
]
```"

**P1:** nothing.

**P2:** "The contracts have grown by additions for notifications on a phone (sections 8, 16, 18, 19; 19.5 has the table of kind, page and tag). Yours: an area may define `setup(core)`, called once
before the socket opens; `core.push` is `None` until P13's area sets it; every message of contracts 16 is offered to `core.push.tell(kind, text, view, tag, silent)` once, before the chat,
and goes there without a sound when it answers True (a forwarded one not at all); `core.lock_all()` calls `core.push.lapse()`; the op `notice {kind: job|disk|away, text, view, tag,
silent?}`, 20 an hour, never into the chat; `chat?: bool` in the op `forward`; the test key `push_api` in the settings. Without `core.push` nothing is different. I saw at 08:14 that all of it is
there with `test_root_core_push.py`; then only say so in your report. The verbs of `push.*` are P13's."

**P4:** "Contracts 8 and 18 have grown by additions: `ctx.root.notice(kind, text, view='', tag='', silent=False)` and `ctx.root.forward(app, title, body, chat=True)` (both are there already), and the
list of what an area may use in `setup(app)`: `app.ctx`, `app.config`, `app.state_dir`, `app.clock`, `app.spawn`, `app.off`, `app.jobs.rows()`, `app.topics.read_once(name)`. Keep these names; P13 builds on
them. Nothing else."

**P6:** "What makes the page an app of its own is P13's now (ui-shell.md 10, contracts 19 and 20): leave `sw.js`, `offline.html`, the manifest, `shell/install.ts`, `shell/newBuild.ts` and the banner as
they are now, P13 goes on from them after your report, and may put its lines into the files of yours that its entry in SPEC.md names. From you: `holdPage` (is there), and `check.sh` without an
area checks the core alone. `?view=` takes every page id, `approve` and `lock` (contracts 17); P13 adds what is missing in `firstPath`."

### Decided, and what was rejected

- **vpc-root sends**, not the agent (the key would be in reach of everybody at girni's login) and no process of its own (second user, unit and socket for the kind of request that vpc-root makes to
  Telegram already). The list of four push services keeps it from calling anything else.
- **One key and one registration for each PC**, because a registration takes one key. One shared key: girni could send in mercy's name.
- **Chat and phone**: the chat keeps every message and falls silent only when a *phone* that used the app within 14 days took the push. The new kinds go to the phone only, because of "all those messages
  spam".
- **Lock everything ends the subscriptions**, the page hands them in again after the next unlock; no message about lapsed ones.
- **"Lock everything" on a notification opens the question** and does not lock by itself: an address that acts by itself could be sent to him by anybody.
- **No APK**, no `window-controls-overlay`, no badge on the icon, no renewal inside the service worker (`pushsubscriptionchange` does not exist on the iPhone; the page renews at each unlock).
- **The installer goes back by itself** when the page does not start (`data-started`, headless Chrome), one version is kept.
- Whether "all the same options as available in Telegram" means the chat's Claude sessions and logins too: yes, by his words of 08:04; that became P14.

### Tried on mercy, 23 December (scripts in the session's scratchpad `trial/`: `push_trial.py`, `chrome.mjs`, `tls.mjs`, `click.mjs`)

- RFC 8291 appendix A byte for byte: Python 3.10 with `cryptography` 3.4.8 (girni's versions, not girni itself), 3.12 with 3.4.8, Ubuntu's 3.14 with 46.0.5; 0.1 ms a message.
- Google's push service: two messages encrypted and signed in Python, `http.client`, HTTP/1.1, answered 201 after 0.6 s, one shown by Chrome 159 (the other was replaced by it: **same tag across two
  registrations of one origin**, hence the PC's name in the tag). Apple's, Mozilla's and Microsoft's service answer to HTTP/1.1; no subscription of theirs was tried.
- Two registrations of `/sw.js` hold two subscriptions with two keys; a second key on one: `InvalidStateError`.
- Behind a test certificate a service worker needs `--ignore-certificate-errors-spki-list`; `ignoreHTTPSErrors` alone is not enough.
- Offline page with a silent server after the time limit, and without a network; `Page.getInstallabilityErrors` empty; a click dispatched in the worker reaches the open page also from the second registration.
- Facts about browsers from MDN's compatibility data, Apple's and WebKit's pages and the draft of the Push API, all read that morning.

## Packages cut (23 Dec, 07:30 to 07:50): `spec-run/PACKAGES.json`

13 entries, P0 to P12, ids equal to the reports in `build-run/`, so `build` with `run` = `build-run` skips what is done. Files, dependencies and risk are those
of SPEC.md (compared by script; `pieces.py packages` has no notes). With P1, P2, P4 and P6 done the waves are P3, P5, P7 to P11 (as many at once as memory
allows, two GiB each), then P12.

What the file adds to the plan, and why:
- `agent` in every entry. `build` gives no model; the model rules read the first 400 characters (title and goal). The goals name what is critical, and
  tried against `hooks/lib/model_mode.py` they give Opus for P1 to P7 and P12, Sonnet for P0 and P8 to P11, as the plan's table wants. Whoever rewords a
  goal tries it again.
- `vpc/tests/data/<package>/` for recorded outputs and helper modules of the tests (P3, P5, P8 to P11), because `vpc/tests/fixtures/` belongs to P2.
- `apt_argv` (P3) and `simulate_argv` (P9), compared by P12: the sheet has to show what then runs, and the two are written side by side.
- Who answers which `caps`: P5 `mutter x11 rtc`; P9 `docker pm2 wake`; P10 `wifi warp bluetooth sound_out camera`; P11 `face_guard extension`; the core
  `desktop own`.
- Xvfb unpacked once into `~/.cache/vpc-xvfb` (tried: starts, no library missing); commands that fail on a skipped test (P5, P8, P11, P12).
- `install.sh --dry-run` has to end well although `~/.config/vpc-front` does not exist before the release.

For the lead:
- P0's leftovers are in (requirements, venv, `mask.py`, the rule for `dbus`): 348 tests pass on 3.12 and 3.10 (07:45).
- P1, P2, P4 and P6 were started from SPEC.md, not from this file. Tell them, or look at the end: P4's loader takes a module without `HANDLERS`
  (`areas/settings_rows.py`); P6's `check.sh` works several times side by side, the app builds with no area, and its report says how to look at a page without
  a server; P2's and P4's reports say how a test calls one verb or handler.
- When these four have reported, compare their files with `owned_paths`: the review reads only what a package owns.
- `test_skeleton.py` runs before `build` starts wave 2. `build` goes from wave 2 to P12 without a stop; P12's brief therefore compares the bot's files with the
  running folder itself (equal at 07:33).

## Round 4 of the readers (answered 23 Dec, 07:18 to about 07:50; round-4.json holds every id)

36 points: 33 fixed, 3 stay with the owner (r4-requests-1 girni, r4-requests-4 brightness, r4-requests-5 how often the PIN), none contested or declined.
P1, P2, P4 and P6 are being built from `spec-0725/` and compare it with `spec/` before they finish. **The frozen contracts.md already holds the first
half of this round** (sections 2, 5.1, 8 `read`, 9 `page`, 10.3, 10.4), so that comparison does not show those; the list below is complete.

What changed, by package:

| P | Change |
|---|---|
| 0 | the registry follows contracts 10.3 already (checked: its document test passes). **Still open:** `vpc/requirements.txt` holds only aiohttp, it needs `dbus-fast==5.0.26`, `pulsectl==24.12.0`, `httpx==0.28.1` too, and `vpc/.venv` has to be filled again; in `protect` a signal to a program in the cgroup of `dbus` is free, only the bus daemon itself counts (10.2); `mask.py` stands in contracts 18 |
| 1 | nothing |
| 2 | no `chat_buttons` any more (contracts 2, 16): messages always carry their buttons; `phone` is true exactly for a device paired with `android` or `ios` (5.1); broken input in the five messages of a stranger; closed door as a test; `sys.auto_updates` on is refused with `list_only` |
| 3 | sources of `smart` and `bmc` (8); `pkg.snap.install`; `sys.auto_updates` is `D` on a shared PC |
| 4 | ctl `page` and `ready.pc.caa` (from its own `config.json`); the fake screen child of `stack.py` reports `pause` and `resume` as type 3 (14.4) |
| 5 | the child obeys both paths alike, type 3 to the agent, `hold` from the agent (14.4); wheel: one notch per 100 px or 3 lines |
| 6 | the sentence about the certificate per PC from `pc.caa`; `platform` of a phone's browser; "Set up" only when `devices` could be read; "Not set up yet, or off" for a PC that this device never knew and that does not answer; `{note}` of `vpc.off`; no `view=devices` |
| 9 | verdict before the unlock; types of file systems; timers on and off; snaps by name; `{note}` for Lock and Screens off on girni |
| 10 | usage without loopback, containers from `/proc/<pid>/net/dev`; the camera page is named |
| 12 | the bot goes live with mercy; `info()` has `vpc: {host, up}`; buttons and menu button lead to girni's page while mercy's is not up; the installer restarts the bot, which sets the menu button; `projects_roots` from `PROJECTS_ROOT`; may repair faults between packages in any file of `vpc/**` and `front/**` |

Checked by command: the panel runs on both PCs and equals the working copy (every bot file the same at 07:20); it answers an unknown button with "That
button is from before."; girni's 19 containers all have their own network, `cgroup.procs` and `/proc/<pid>/net/dev` are readable without root, and
`GET /containers/json` carries `HostConfig.NetworkMode`; `ipmitool sdr type Fan` and `Temperature` take 2.2 s each; both PCs have linger, automatic login
and automatic updates on; both have one NVMe disk and no `smartctl` or `nvme`; `snap … -- <name>` works.

Decisions of this round:
- **`chat_buttons` is out.** It existed only because the running bot was the one before the panel. Now mercy's bot goes live just before mercy's
  installation, and only girni waits (decision 1). `~/.cache/bot-before` holds the bot before the panel and stays; the release copies to
  `~/.cache/bot-before-vpc`.
- **mercy turned off**: rejected to keep its door open for the static page (off has to mean that nothing answers); the bot leads to girni's own page.
- **Camera**: a picture per tap (`cam.snapshot`, P10, behind the unlock), no live video.
- Brightness stays with him, because 03-DECISIONS 5 names `ddcutil` as "not without him".
- From P0's report: `<argument>_b`, `typed` with several folders, the own copier instead of `cp -a` and the rule for `dbus` now stand in the documents.

For the lead, to ask him now that he is awake, in one list: decision 1 (girni), 2 (DNS entries before the PIN), 9 (how often the PIN), 16 (ddcutil), and
the word "delete" for the trial app. Not tried here: anything on the Docketrun server, input on girni's screen, a real Telegram client.

Next: PACKAGES.json from "## Detailed Implementation Plan" (13 packages; P0 done, P1, P2, P4, P6 running).

## Round 3 of the readers (answered 23 Dec, from 06:10; round-3.json holds every id)

36 points: 35 fixed, r3-requests-1 stays with the owner (decision 9). **The build has begun beside this** (01-STATE.md, 06:34): P1 is being built, so
contracts 3 and 4 and the image in install.md 2 stay as P1 got them (only new in 4: `config.json` carries the PCs without `wake`); P0 waits for this
round.

Checked by command before answering:
- girni's two programs run as `DOCKET-Flask_Application-5001` and `DOCKET-dataupload-sendviolationdata` (first string of cmdline; exe python3.10), for the
  kernel cut to 15 characters. The names in the plan would never have matched, not even uncut. AnyDesk is a process there, no unit; `dva_onair_psql` is a
  container. pm2 5.4.3 with five apps, `pm2 jlist` takes 0.12 s, PATH and PM2_HOME stand in the daemon's environ. mercy has pm2, but no daemon runs.
- A layout of `ApplyMonitorsConfig` method 1 is gone at the next start of GNOME Shell; one written into `monitors.xml` is used, also without
  `<layoutmode>` and beside other configurations (private headless shell, GNOME 50; not tried on GNOME 42).
- Portal store on mercy: values differ per table (`yes`/`no`, `GRANTED`/`DENIED`, `EXACT`/`NONE` + time), app names too (`.desktop` only in `gnome`).
- Coolify 4.7.13 (source on GitHub): `POST /applications/dockerfile` wants base64; `GET /github-apps/<id>/repositories` exists. The throwaway image of
  the trial ran on mercy. Not looked at with the token: whether the GitHub App sees the bot's repository.
- Face Guard pauses its auto-lock 30 minutes after `/api/unlock`; a second call extends it and sends no alert when it is already unlocked.
- Injected input resets Mutter's idle time (study a1, line 83). needrestart is on neither PC. fwupdmgr has `--no-reboot-check` on both.

Decisions of this round:
- **Decision 16 shrank**: single pm2 apps (`pm2.op`, topic `pm2`), traffic by hour, day and month on every PC (the agent's own record, so `vnstat` is not
  installed anywhere, against 03-DECISIONS 5 "mercy only: vnstat": one mechanism, no package, girni has it too) and switching girni on (`power.wake`, a
  magic packet, `wake` in pcs.json) are built. Only brightness waits, because 03-DECISIONS 5 names `ddcutil` as "not without him".
- **One rule for locking again** (contracts 7): closed, paused or dead stream, end of the app unlock, lock_all, off, start of the agent.
- **Audit turned round**: every action leaves a line except the listed ids with `log: false`; vpc-root writes `act` for every `D`, also one that the
  agent runs.
- **Browser door**: strangers can only stop the asking; closed by him it keeps every browser out.
- **`caps` come from the areas** (`async caps(ctx)`), and test fixtures may replace them; nobody owned that before.
- **Trial on the real server** beside wave 1 with a throwaway app, because everything rests on it; it goes through the lead, and a gate may stop it.
- Found while correcting, not by a reader: a `D` action proves itself with the fingerprint token and brings no new one; the screen area reports `pause`
  to the core with `ctx.paused`; `ctx.guard` has a `keep` hook (displays); `monitors.xml` follows `XDG_CONFIG_HOME`, so no test writes his file.

For the lead: `vnstat` does not come with the installation any more (01-STATE.md, 06:34, says it does). Do before wave 2: the trial and the look at the
GitHub App (install.md 2). Decision 9 (how often the PIN) is best asked together with decision 1. A check script of the ids, the vector, the long lines
and the file owners ran clean at the end; the packages share no file except `vpc/tests/e2e`, which P4 hands to P12.

Next: another round of readers if the lead wants one, or cutting PACKAGES.json from "## Detailed Implementation Plan" (13 packages, P1 runs already).

## Round 2 of the readers (answered 23 Dec; round-2.json holds every id)

44 points: 43 fixed, none contested or declined, r2-requests-6 went to the owner (decision 16). Next: round 3 of readers, or cutting PACKAGES.json from
"## Detailed Implementation Plan" (13 packages, P6 now waits for P0, P12 owns the new `vpc/tests/test_whole.py`, P0 the new `vpc/pcs.json`).

Checked before answering, all true: the running bot (`~/CODE_FILES/Telegram_bot_claude_control/bot.py`) has no branch for `k` or `vpc:` and no
`/lock`; girni's login holds `DOCKETRUN_EC2/ajay.pem` and a GitHub token (names and modes seen); mercy's `authorized_keys` is empty, so girni has no
ssh way to mercy; `user@1000.service` is an ordinary row with KillMode=mixed and no Restart; no venv has `gi`, `/usr/bin/python3` has it on both;
`<Super><Shift>Escape` is Mutter's `cancel-input-capture`. systemd's stop relations (RequiredBy, RequisiteOf, BoundBy, ConsistsOf, PropagatesStopTo),
followed to the end, add protected things to 2 of 246 services on mercy and 4 of 165 on girni and to no other. `apt-get -s remove` on mercy really
takes network-manager, wpasupplicant, dbus, systemd. ufw is off on both PCs.

Decisions of this round:
- **Chat before his word**: vpc-root sends callback buttons only with `chat_buttons: true` in root.json (the installer sets it when the running
  `bot.py` has the handler `^vpc:`, so a rollback of the bot takes them away again); before that only `web_app` buttons. Rejected: patching the running bot (live app, gate), asking him before mercy.
- **PCs are data**: `vpc/pcs.json`, `shared` in place of names (`level_shared`), because he said "wherever I install the bot" twice.
- **Questions**: one `ask_if` and argument values in the texts (`{on}` reads on or off). Rejected: per-value text tables.
- **Protection**: row for `user@*`, rule "what stops with it counts too", kind `package`, `would_close` before the firewall goes on.
- **mercy's CAA entry before the first PIN** (recommended, not enforced), because girni's shared login can use the Docketrun server.
- **danger_minutes** (0 = every time) is the switch for "once every few hours" (decision 9); decision 16 holds what is left out though reachable.
- **Uploads** carry `mtime`; a leftover part of another file is thrown away. A nonce of a waiting browser lives until its request ends.
- Found while correcting, not by a reader: levels of topics had no home (now `registry.TOPICS`), the audit log would have taken pasted text of root
  terminals and written files (now every argument named `text` is left out), the test mode had no clock (now key `clock`), and the chat page had red
  buttons where `DESIGN.md` allows red only behind a second tap.

- Texts per PC are `before: {"mercy", "girni", "*"}`; `needs` names `caps`, which now also have `warp` and `own`; the verb, not vpc-root's core, asks
  `protect`.

For the lead's report in the morning (05-MORNING.md is his file, not changed here): the CAA entry for mercy belongs before the first PIN, with the
reason in SPEC.md decision 2; "danger every time" is stricter than what he was told.

## Round 1 of the readers (answered 23 Dec, about 05:20; round-1.json holds every id)

Nothing contested, nothing declined; r1-requests-3 went to the owner (decision 9), all others are corrected in the files. What was decided:

- **Release order** (install.md 3): front-keys → server app → mercy → he pairs → after ONE word from him chat panel + girni → DNS. The server app and
  the one push are approved in 00-USER-PROMPT.md (answers 1 and 5), so they are no open decision any more. Chat panel and girni wait, because the
  production gate refused at 02:29 (01-STATE.md); never write a step that goes around a gate. The installer sets the chat's menu button on mercy,
  so Telegram works before the new panel is live. `~/.config/vpc-front` holds both front keys, so PC_KEYS is complete at once.
- **Services that carry the link** (NetworkManager, wpa_supplicant, systemd-resolved, warp-svc, dbus): restart yes, stop/disable/mask/signal refused.
  Rejected: a 60 s guard, because disable and mask bite only at the next restart, long after a Keep. A root terminal refuses nothing.
- **Protected processes**: `proc.protected`, `protect.check(kind, name, op, pc)`, `check_pid` (name, unit or container by cgroup, protected
  child). `need_danger` carries `extra {why, act, args}`, `useAct` offers it. girni's GNOME Terminal asks before closing (confirm-close is true there).
- **girni's own page** is another origin: connected once (code from the app, button "Open girni's page" in the chat); `origin` goes to vpc-root
  with `auth`, `pair`, `web_begin`; Check opens the page on which the browser asked; mercy sets the menu button again when `heard` changes.
- **Fingerprint**: Telegram keeps one value per bot (max 1024 characters, read in telegram-web-app.js). Both PCs' tokens in one JSON, only on
  mercy's page (else girni's page could read mercy's token). `wrong_token` does not count as a wrong PIN.
- **Messages in the chat**: only paired, web_ask, web_added, lockout, reverted, code_changed (+ forward). The op `notice` is gone; `log` instead.
- **Shared code** (P0): `vpc/common/files/`, `vpc/common/term.tmux.conf`, `vpc/pytest.ini`; face_guard.py is installed beside sessions.py.
- **App core** (P6) draws QuickGrid, SettingRows and the `ask` sheet; rows whose backend is an action carry `act {id, arg, args}`.
- **Agent core** (P4) locks again what the app unlocked; test mode has `fixtures`, `env`, `local_ctx`.
- **Tests**: 15 end-to-end scenarios (one per area is new), a run on the real mercy that puts back what it changes and prints which actions never ran.
- One name for closing: **Lock everything** = `/lock`, always every PC that answers. "Paired devices" = access list, "Devices" = hardware.

Verified by command on 23 Dec: pytest loads the bot's conftest.py without `vpc/pytest.ini` and not with it; apt simulation 35 new packages on
mercy, 2 on girni, 0 upgraded, 0 removed; all pinned npm, PyPI, Go and Docker tags exist; `GSETTINGS_BACKEND=keyfile` with a private
`XDG_CONFIG_HOME` writes nothing to the desktop; no CAA entry for pc.docketrun.in; bot-next has its own git remote (GitHub), `.venv` there is a link
that `.gitignore` misses; mercy has no Xvfb; mercy's `fd` lies in the home folder (never run it as root).

## Progress (newest first)
- 05:20: round 1 answered, all eleven files corrected. Next: round 2 of readers, or cutting PACKAGES.json from "## Detailed Implementation Plan".
- 02:35, 23 Dec: started writing. Direction is NOT open (03-DECISIONS.md settles it), so stage "document".
  Target: `spec/SPEC.md` plus part files beside it (the lead allows several files). Weekly limit at 99 % until 04:30:
  write files one by one; `draft.json` is saved only at the end.

- 02:55: `spec/contracts.md` is written (channel, crypto, root socket, ctl socket, registry, settings rows, streams,
  files, notices, web core API, PC area API). Next: security.md, ui-*.md, install.md, tests.md, SPEC.md (with the
  packages under "## Detailed Implementation Plan"), then draft.json.

- 03:10: part files written: contracts.md, security.md, ui-shell.md, ui-overview.md, ui-settings.md, ui-screen.md,
  ui-terminal-files.md, ui-chat.md, install.md, tests.md. Next: SPEC.md with packages (P0 shared code (Sonnet), P1 front
  +door, P2 root core, P3 root verbs, P4 agent core (+e2e skeleton), P5 screen PC, P6 web core, P7 screen view, P8
  terminal+files, P9 system, P10 network+devices, P11 settings+desktop, P12 chat+install+e2e), then a consistency read,
  then draft.json.

- 03:15: SPEC.md written with 13 packages (P0-P12), draft.json saved. Now: self-review (consistency of names between
  files, goal-backwards check). After that update draft.json and return.

- 03:30: self-review done (desktop relock, chat login switch = PIN bypass now a risk + decision 14, list topics need
  unlock, change states + SIGHUP, check.sh for parallel web checks, pins of npm packages). draft.json updated: 15 open
  decisions, 13 packages. The spec is ready for the readers.

- 03:40: writing step finished and returned (stage document).

## For answering readers later
- Contracts are in spec/contracts.md; a change there is the only way to change a name. Do not grow the spec for wishes
  nobody asked (not-in-this-version list in SPEC 12).
- Known weak points readers may raise: TLS passthrough through the real Coolify proxy untested (needs his yes to
  deploy); real Telegram clients never tried; PIN does not stop local programs (askpass, docker group) by design;
  chat login switch needs no PIN (decision 14); Python-only link would need TLS-in-TLS, hence the Go door.

## Decisions of the writing step (contracts.md has the detail)
- No app-layer encryption inside TLS (TLS now ends on the PC): PIN/passkey/passwords are sealed (ECIES P-256) to
  vpc-root's key, root/danger actions are signed envelopes with the device key. Rejected a10's record layer: duplicates
  TLS, needs a protocol on every socket and video frame.
- Registry in vpc/common/actions/*.py written by the root-core package (all entries); root verbs in one Opus package;
  agent areas and web areas auto-discovered, so feature packages share no file.
- Agent server = aiohttp 3.14.5 on a Unix socket (WebSocket + PUT/GET files). deps: dbus-fast 5.0.26 (py3.10), pulsectl
  24.12.0, httpx 0.28.1; vpc-root uses apt python3-cryptography only. Web: React 19.3.1, Vite 8.4.5, TS 5.9.3,
  vitest 5.1.2, xterm 6.1.0-beta.340 (+fit 0.12.0-beta.336, unicode11 0.10.0-beta.334, web-links 0.13.0-beta.334,
  webgl 0.20.0-beta.333), uplot 1.6.32, @tabler/icons-react 3.61.0, fontsource atkinson next/mono + cascadia 5.3.1.
  Go toolchain go1.26.12 (mercy has 1.26.8: GOTOOLCHAIN downloads).
- Traefik 3.7: TCP proxyProtocol label is deprecated but present; front accepts with or without a PROXY line.
- Coolify API: custom_labels must be base64.
- Not built (not asked): send files via chat, chat file receive, pm2 per-app control, Claude/GitHub screens in the app,
  TURN, root size search... (rfiles.du/search are in), push notifications.

## Every request in the owner's words (00-USER-PROMPT.md) and where it goes
1. Run terminal commands from Telegram. 2. See network usage. 3. Speed test. 4. CPU and RAM usage.
5. Complete access to every PC the bot is on (mercy, girni). 6. Run as sudo. 7. Run as user. 8. Terminals in folders.
9. A real terminal interface in Telegram. 10. Plan, implement and TEST each and every thing end to end.
11. All PC features incl. settings: see Wi-Fi/Bluetooth, enable/disable Wi-Fi, change the IP.
12. "Virtual PC / virtual clone in my Telegram": restart, enable, disable anything, do anything.
13. Use Telegram advanced features, "live bot", Mini App. 14. Every minute part of the PC in Telegram.
15. Research online what Ubuntu and Telegram offer (done: study/, research/). 16. Review and fix until perfect.
17. Public address: Docketrun Coolify. 18. See the monitor or monitors of the PCs.
19. From Telegram Web/Desktop Mini App: control with mouse, cursor, keyboard "properly, smoothly".
20. Pixel perfect, curated, "damn mind blowing" UI. 21. Phone: drag on the touch screen moves the mouse.
22. pc.docketrun.in in a normal browser without Telegram, "if it is not possible or simply makes things worse, don't".
23. (01:41) Chat side easy, intuitive, professional, premium, no message spam; use design skills
    (built separately in ~/.cache/bot-next: panel.py etc., 90 tests, not deployed; see 01-STATE.md).
Earlier orders that belong: PCs named mercy and girni in the bot; girni gets Documents/CODE_FILES, project list,
root claude as on mercy; /start asks which PC, pings both, 2 cards; GitHub login in the bot for both PCs.
Process wishes: parallel sub-agents (8-10 audit, 10 research, 10 implementation), review, test, fix, again; ask doubts
before he sleeps; keep going at night on any cost. Commit and push once, "after the virtual pc"; then deploy.

## Where the words contradict each other, and the reading taken
- "Do anything" vs. PIN, 60 s way back, held buttons: everything is offered, dangerous things tell the truth first.
- "Every minute part" vs. lock screen, login screen, BIOS, disk password: offered where reachable, else listed with the reason.
- "Restart ... anything" vs. mercy stays off at its disk password: offered, with that sentence on the confirm.

## Sources already read in this step
00-USER-PROMPT, 01-STATE, 02-FACTS, 03-DECISIONS (wins over reports), 04-SUMMARIES (all). Workflow script:
readers get the path of SPEC.md and the repository; packages are cut later from "## Detailed Implementation Plan".
Code: ~/.cache/bot-next (CLAUDE.md, bot.py, panel.py, views.py:`pc_page` has the marked place for web_app rows,
ui.py, pcs.py, lead.py, agent.py OPS, sessions.py in_login_shell, guard_ui.py, github.py, fakechat.py, conftest.py).
Security: study/a10, study/a11, research/r10.

## Design decisions made while writing (and why)
- PC side door: a small Go program `vpc/door/` (child of vpc-agent) does the link to vpc-front, TLS with autocert
  (TLS-ALPN-01) and static files; vpc-agent (Python) speaks HTTP/WebSocket on a Unix socket. Why: TLS-in-TLS over
  the link is not clean with asyncio on girni's Python 3.10; Go's autocert answers TLS-ALPN-01 by itself.
  Keeps "TLS ends on the PC" and "three parts". Rejected: Python `acme` + ClientHello parsing (much more code).
- Link PC to front: TLS with SNI = the PC's name, ALPN "vpc-link/1", front's self-signed cert pinned on the PC,
  per-PC key, spare connections (no control channel).
- mercy accepts only Origin https://pc.docketrun.in; girni accepts pc.docketrun.in and pc-girni (a11: mercy takes
  nothing from girni).
- Inner channel to vpc-root (a10) is kept; unlock is per device in vpc-root memory (phone+fingerprint 4 h; else
  15 min idle, 4 h max); browser door shows nothing before unlock, Telegram shows "look" figures.
