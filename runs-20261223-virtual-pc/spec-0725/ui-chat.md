# The chat: the bot's side of the virtual PC

Part of [SPEC.md](SPEC.md). Package "chat". Contracts: [contracts.md](contracts.md) 9 and 16. The look and wording rules of the chat stand in the
repository's `DESIGN.md` (one panel that changes in place, symbols ● ○ ◐ ✓ ✕ ‹ ↻, no emoji, red only behind a second tap).

In the working copy the chat is one panel (`panel.py`, `views.py`, `bot.py` routes) that lists PCs, projects and sessions. It stays. The virtual PC
adds to it, and **nothing changes until the virtual PC is installed**: `vpc_ui.app_host()` reads `host` from `~/.config/vpc/agent.json`; without that
file there are no new commands and no menu button, and the rows below appear only on the page of a PC whose `info` says `vpc: true` (the same
file on that PC). So the panel can be deployed before girni has its virtual PC.

The other way round, on mercy the virtual PC is there first: the bot that runs until decision 1 of SPEC.md is given has neither this panel nor
anything of this file. For that time the installer sets the menu button, and vpc-root's messages carry only buttons that open the app
(`chat_buttons`, contracts 16).

## 1. Entry points

- **Menu button** of the owner's chat: `set_chat_menu_button(chat_id=<owner>, MenuButtonWebApp("Virtual PC", WebAppInfo("https://<host>/tg/")))`
  with the own host, by the bot that listens, so that it opens the PC that answers. The hook `on_listen` of `lead.py` sets it when polling starts
  (mercy at its start, girni at a takeover) and, on the first PC, again whenever `heard` in `Listener.wanted` changes: mercy's updater keeps
  running through a network drop, so without this the button would go on opening girni's page after girni had taken over.
- **PC page** (`views.pc_page(pc, info, guard, app)`, `app` = base URL or `None`): after "Claude at ~" the rows `[Open mercy]` (`web_app`
  `…/tg/?pc=mercy`), `[Screen] [Terminal]` (`&view=screen|terminal`), `[Status]` (`vs:<tag>`). mercy's bot uses mercy's page for both PCs; when
  girni's bot listens it uses girni's page, for girni only.
- Never a reply-keyboard `web_app` button (its `init_data` is empty).

## 2. Panel pages (routes in `bot.py`, pages in `vpc_views.py`)

```
mercy › Status
● virtual PC on · browser door open
CPU  ██░░░░░░░░  12 %          <pre>: RAM, CPU, Disk, temperature, ↓ ↑ rates
RAM  █████░░░░░  14 of 30 GB
Speed ↓72 ↑50 Mbit/s, 2 days ago
Watching now: Ajay's phone (screen)
[Speed test] [Paired devices]
[Lock everything]                    asks first; the button that does it is red
[Turn off virtual PC]                the same
[‹ mercy] [↻ Refresh]
```

When it is on with `links: 0`, the second line is "○ virtual PC on, but without a link to the server: the app does not reach mercy now."

| Data | Page |
|---|---|
| `vs:<tag>` | status (ctl `status`); "✕ The virtual PC is not running on girni." with [Try again] |
| `vq:<tag>` | speed test (ctl `speed`), "◐ Testing mercy's line, about 25 s"; girni asks first ("uses about 460 MB of the office line") → `vr:<tag>:<ts>` runs it |
| `vd:<tag>` | paired devices (ctl `devices`): one line each ("Ajay's phone · Telegram · 2 min ago"), [Remove …] per device (`vx:<tag>:<device>`), [Remove all browsers] (`vb:<tag>`), [Close the browser door] (`vc:<tag>`; popup "Closed for every browser. Open it again in the app."); on a PC that is not the listener's own also [Open girni's page] (`web_app` → `https://<its host from status>/tg/`), which he needs once to connect that page (ui-shell.md 4.1) |
| `vx:<tag>:<device>` → `vy:<tag>:<device>:<ts>` | ask, then remove |
| `vl:<tag>` → `vk:<tag>:<ts>` | "Lock everything on both PCs? Screens and terminal views end and need the PIN again. Programs go on running.", then ctl `lock_all` on every PC that answers |
| `vo:<tag>` → `vz:<tag>:<ts>` | "Turn the virtual PC off on mercy? The app no longer reaches mercy; mercy itself, its terminals and Claude go on running. Only `sudo vpc on` at the PC turns it on again." then ctl `off` |

A "do" button older than 60 s answers with a popup and shows the question again (a PC that takes over may answer queued taps).

## 3. Commands and messages

- New commands in `COMMANDS` (only when installed): `/status` (both PCs: a short status block each) and `/lock` (the same as **Lock everything**,
  without a question: "✓ Locked: mercy, girni.", or which did not answer).
- Buttons on the messages that vpc-root sends (contracts 16), handled by `vpc_ui.on_vpc_button`, registered with `pattern=r"^vpc:"` before
  `on_button`, `allowed()` first: `vpc:deny:<tag>:<req>` (ctl `deny_web`, message becomes "Refused."), `vpc:lock:<tag>` (the same as `/lock`: every
  PC that answers, whichever PC sent the message; popup "Locked: mercy, girni."), `vpc:remove:<tag>:<device>` (`remove`, message becomes
  "Removed."). The **Check** button of a browser question is a `web_app` button and opens the app. `OK` uses the existing `k` handler.
- None of these new buttons does anything dangerous: no restart, no network change, no PIN, no approval. They look, or they take access away.

## 4. Code

- `agent.py`: `async def vpc(cmd: str, args: dict | None = None)` in `OPS`: one request to `$XDG_RUNTIME_DIR/vpc/ctl.sock`
  (`/run/user/<uid>` when unset), 60 s for `speed`, 10 s otherwise; `info()` also returns `vpc: bool`.
- `vpc_ui.py` (flows: fetch, draw, popups; ≤ 250 lines), `vpc_views.py` (pure page functions).
- `bot.py`: routes `vs vq vr vd vx vy vl vk vo vz vb vc`, commands, the `^vpc:` handler. `lead.py`: the `on_listen` hook. `views.py` and
  `home_ui.py`: the new rows. `fakechat.py`: `web_app` buttons can be read by label (their URL), a FakePc answers `vpc`.
- `conftest.py`: `own_world` also points `vpc_ui.AGENT_JSON` to a file that does not exist, so that the present tests see the same bot on a PC with
  and without the virtual PC.
- `pytest.ini` (new): `norecursedirs = vpc front .venv .git __pycache__ node_modules *.egg` so that the bot's tests do not collect the virtual
  PC's tests. `.gitignore`: `.venv` (in the working copy it is a link, which `.venv/` does not cover), `vpc/web/node_modules/`,
  `vpc/web/dist/`, `vpc/.venv/`, `vpc/door/vpc-door`, `front/vpc-front`, `vpc/web/test-results/`.

## 5. Tests (`test_vpc_ui.py`, driven through `fakechat.py` by button labels)

Without `agent.json` the bot is as before. With it: the `web_app` rows point at this PC's host with `pc=` of the page's PC, and a PC without `vpc`
in its `info` has none; status shows the figures; an offline agent shows the sentence; remove, lock and off need two taps; a stale "do" button
asks again; `vpc:deny` calls the right PC; `vpc:lock` from girni's message locks both; after a beat that reached nobody and one that reaches girni
the menu button is set again; a foreign user id is refused; no button on any page sends a command that changes the PC except remove, lock and off.
The present tests stay green: `.venv/bin/python -m pytest -q`.
