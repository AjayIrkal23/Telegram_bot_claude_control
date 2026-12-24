# The chat: the bot's side of Docketrun Assist (the virtual PC)

Part of [SPEC.md](SPEC.md). Package "chat" (P12); files in the chat are P16 ([ui-transfer.md](ui-transfer.md) 2). Contracts: [contracts.md](contracts.md) 9, 16 and 22. The look and wording rules of the chat stand in the
repository's `DESIGN.md` (one panel that changes in place, symbols ● ○ ◐ ✓ ✕ ‹ ↻, no emoji, red only behind a second tap).

The chat is one panel (`panel.py`, `views.py`, `bot.py` routes) that lists PCs, projects and sessions; it runs on both PCs. It stays, and the virtual
PC adds to it. **Nothing but the way in for files (ui-transfer.md 2) changes until the virtual PC is installed**: `vpc_ui` reads `host` from `~/.config/vpc/agent.json`; without that file there
are no new commands and no menu button, and the rows below appear only on the page of a PC whose `info` has a `vpc` (section 4; an older bot on that
PC sends no such key). So the new bot goes to mercy first, just before mercy's virtual PC is installed, and to girni together with girni's (install.md
3).

## 1. Entry points

- **Menu button** of the owner's chat: `set_chat_menu_button(chat_id=<owner>, MenuButtonWebApp("Assist", WebAppInfo("https://<host>/tg/")))` with
  the own host, by the bot that listens, so that it opens the PC that answers. The hook `on_listen` of `lead.py` sets it when polling starts (mercy at
  its start, girni at a takeover) and, on the first PC, again whenever `heard` in `Listener.wanted` or the `up` below changes: mercy's updater keeps
  running through a network drop, so without this the button would go on opening girni's page after girni had taken over.
- **PC page** (`views.pc_page(pc, info, guard, app)`, `app` = base URL or `None`): after "Claude at ~" the rows `[Open mercy]` (`web_app`
  `…/tg/?pc=mercy`), `[Screen] [Terminal]` (`&view=screen|terminal`), `[Status]` (`vs:<tag>`). mercy's bot uses mercy's page for both PCs; when
  girni's bot listens it uses girni's page, for girni only.
- **When mercy's page does not load although its bot listens** (its virtual PC is turned off, or its door has no link; ctl `page` says `up: false`,
  asked with every beat and every PC page), the menu button and girni's rows lead to girni's own page as long as that is `up`, and mercy's page has
  only `[Status]`. When it is `up` again, they change back.
- Never a reply-keyboard `web_app` button (its `init_data` is empty).

## 2. Panel pages (routes in `bot.py`, pages in `vpc_views.py`)

```
mercy › Status
● Assist on · browser door open
CPU  ██░░░░░░░░  12 %          <pre>: RAM, CPU, Disk, temperature, ↓ ↑ rates
RAM  █████░░░░░  14 of 30 GB
Speed ↓72 ↑50 Mbit/s, 2 days ago
Watching now: Ajay's phone (screen)
[Speed test] [Paired devices]
[Files]                              files in the chat, by P16
[Lock everything]                    asks first; the button that does it is red
[Turn off Docketrun Assist]          the same
[‹ mercy] [↻ Refresh]
```

When it is on with `links: 0`, the second line is "○ Assist on, but without a link to the server: the app does not reach mercy now." When it is
off: "○ Assist off. `sudo vpc on` at mercy, or by a Claude session there, turns it on."

| Data | Page |
|---|---|
| `vs:<tag>` | status (ctl `status`); "✕ Docketrun Assist is not running on girni." with [Try again] |
| `vq:<tag>` | speed test (ctl `speed`), "◐ Testing mercy's line, about 25 s"; girni asks first ("uses about 460 MB of the office line") → `vr:<tag>:<ts>` runs it |
| `vd:<tag>` | paired devices (ctl `devices`): one line each ("Ajay's phone · Telegram · 2 min ago"), [Remove …] per device (`vx:<tag>:<device>`), [Remove all browsers] (`vb:<tag>`), [Close the browser door] (`vc:<tag>`; popup "Closed for every browser. Open it again in the app."); on a PC that is not the listener's own also [Open girni's page] (`web_app` → `https://<its host from status>/tg/`), which he needs once to connect that page (ui-shell.md 4.1) |
| `vx:<tag>:<device>` → `vy:<tag>:<device>:<ts>` | "Remove Ajay's phone from mercy? It has to be connected again with a code from the PC.", then remove |
| `vl:<tag>` → `vk:<tag>:<ts>` | "Lock everything on both PCs? Screens and terminal views end and need the PIN again. Programs go on running.", then ctl `lock_all` on every PC that answers |
| `vo:<tag>` → `vz:<tag>:<ts>` | "Turn Docketrun Assist off on mercy? The app no longer reaches mercy; mercy itself, its terminals and Claude go on running. Only `sudo vpc on` at the PC, or by a Claude session there, turns it on again." For mercy, when girni has a virtual PC, also: "girni then opens on its own page, which the buttons here lead to." Then ctl `off` |

A "do" button older than 60 s answers with a popup and shows the question again (a PC that takes over may answer queued taps).

## 3. Commands and messages

- New commands in `COMMANDS` (only when installed): `/status` (both PCs: a short status block each) and `/lock` (the same as **Lock everything**,
  without a question: "✓ Locked: mercy, girni.", or which did not answer).
- Buttons on the messages that vpc-root sends (contracts 16), handled by `vpc_ui.on_vpc_button`, registered with `pattern=r"^vpc:"` before
  `on_button`, `allowed()` first: `vpc:deny:<tag>:<req>` (ctl `deny_web`, message becomes "Refused."), `vpc:lock:<tag>` (the same as `/lock`: every
  PC that answers, whichever PC sent the message; popup "Locked: mercy, girni."), `vpc:remove:<tag>:<device>` (`remove`, message becomes
  "Removed."). The **Check** button of a browser question is a `web_app` button and opens the app. `OK` uses the existing `k` handler.
- When a phone gets the notifications of the installed app (contracts 19), the same message still stands here with its buttons, but without a sound. What is told
  only to phones (jobs, disks, a PC that does not answer) never comes into the chat. The bot has nothing to do for this: vpc-root sends both.
- None of these new buttons does anything dangerous: no restart, no network change, no PIN, no approval. They look, or they take access away. On the
  panel that asks first and says how it comes back; the buttons under a message (Lock everything, Remove, Not me) act at once, because there it is
  urgent.

## 4. Code

- `agent.py`: `async def vpc(cmd: str, args: dict | None = None)` in `OPS`: one request to `$XDG_RUNTIME_DIR/vpc/ctl.sock` (`/run/user/<uid>` when
  unset), 60 s for `speed`, 10 s otherwise; `info()` also returns `vpc`: the answer of ctl `page` (`{"host", "up"}`, `up: false` when no agent answers
  within 2 s), or `None` without `agent.json`.
- `vpc_ui.py` (flows: fetch, draw, popups; ≤ 250 lines), `vpc_views.py` (pure page functions).
- `bot.py`: routes `vs vq vr vd vx vy vl vk vo vz vb vc`, commands, the `^vpc:` handler. `lead.py`: the `on_listen` hook. `views.py` and
  `home_ui.py`: the new rows. `fakechat.py`: `web_app` buttons can be read by label (their URL), a FakePc answers `vpc`.
- P16 has built before this package: `files_ui.py`, `files_views.py`, `chatfiles.py`, its routes `fl fm fs fx ft` and the handler for files in `bot.py`, its ops in `agent.py`. They are gone on
  from, not written anew.
- `conftest.py`: `own_world` also points `vpc_ui.AGENT_JSON` to a file that does not exist, so that the present tests see the same bot on a PC with
  and without the virtual PC.
- `pytest.ini` (new): `norecursedirs = vpc front .venv .git __pycache__ node_modules *.egg` so that the bot's tests do not collect the virtual
  PC's tests. `.gitignore`: `.venv` (in the working copy it is a link, which `.venv/` does not cover), `vpc/web/node_modules/`,
  `vpc/web/dist/`, `vpc/.venv/`, `vpc/door/vpc-door`, `front/vpc-front`, `vpc/web/test-results/`.

## 5. Tests (`test_vpc_ui.py`, driven through `fakechat.py` by button labels)

Without `agent.json` the bot is as before. With it: the `web_app` rows point at this PC's host with `pc=` of the page's PC, and a PC without `vpc` in
its `info` has none; while mercy's `page` says `up: false`, girni's rows and the menu button point at girni's host and mercy's page has no `web_app`
row; status shows the figures; an offline agent shows the sentence; remove, lock and off need two taps; a stale "do" button asks again; `vpc:deny`
calls the right PC; `vpc:lock` from girni's message locks both; after a beat that reached nobody and one that reaches girni the menu button is set
again; a foreign user id is refused; no button on any page sends a command that changes the PC except remove, lock and off. The present tests stay
green: `.venv/bin/python -m pytest -q`.
