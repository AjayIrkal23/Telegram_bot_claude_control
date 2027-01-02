"""The chat side of GitHub: who a PC is logged in as, and a new login by one-time code (`github.py` does the work on that PC).

A code that is waited for is kept beside the panel state, so that a restart of the bot goes on waiting (`wake`)."""
from __future__ import annotations

import asyncio
import json
import logging
import time
from contextlib import suppress
from pathlib import Path
from types import SimpleNamespace

from telegram.error import TelegramError

import github
import login_views
import panel
import pccall
import views
from panel import Screen, background, finish, panel_for, soon
from pcs import Entry, Offline
from tasks import once
from ui import pc_named

log = logging.getLogger("claude-rc-bot")
VALID = 15 * 60  # seconds that GitHub accepts a code
RETRY = 5        # seconds until a PC that did not answer is asked again
NOTE_EVERY = 1   # seconds between two looks whether he is still on the page of a code
ASKING: dict[str, asyncio.Future] = {}     # PC -> the login whose code is on its way
SCREENS: dict[str, Screen] = {}            # code -> the screen of the last tap that drew it
WAIT = {"chat": int, "pc": str, "code": str, "until": (int, float), "here": bool}   # of a kept code: a damaged file must not stop the start


def _file() -> Path:
    return panel.STATE.with_name("claude-rc-bot.github.json")


def _waits() -> dict:
    """The codes that are waited for, by chat and PC."""
    try:
        found = json.loads(_file().read_text()).items()
    except (OSError, ValueError, AttributeError):
        return {}
    return {key: w for key, w in found if isinstance(w, dict) and all(isinstance(w.get(k), kind) for k, kind in WAIT.items())}


def _keep(key: str, wait: dict | None) -> None:
    waits = _waits()
    waits.pop(key, None)
    if wait:
        waits[key] = wait
    try:
        part = _file().with_suffix(".tmp")
        part.parent.mkdir(parents=True, exist_ok=True)
        part.touch(mode=0o600)       # whoever has the code can answer it with his own account
        part.write_text(json.dumps(waits))
        part.replace(_file())
    except OSError as e:
        log.warning("the GitHub code was not saved: %s", e)


async def show(screen: Screen, pc: Entry) -> None:
    user = await soon(screen, pccall.call(pc, "github", 15), views.waiting(pc.name, login_views.GITHUB))
    if user is None and not github.installed():
        again = [views.button("↻ Try again", f"g:{views.tag(pc.name)}", "primary"), views.button("Log in", f"gl:{views.tag(pc.name)}")]
        return await screen.show(login_views.not_installed(pc.name, login_views.GITHUB, "gh", again))
    await screen.show(login_views.github(pc.name, user))


async def login(screen: Screen, pc: Entry) -> None:
    """A second tap of the button gives the code that waits, or joins the asking for it: another login would make that code worth
    nothing. `screen.again`: he has not been to another page since."""
    key = f"{screen.panel.chat}:{pc.name}"
    kept = _waits().get(key)
    if screen.again and kept and time.time() < kept["until"]:
        SCREENS[kept["code"]] = screen
        if await screen.show(login_views.github_code(pc.name, kept["code"], kept["until"])):
            _keep(key, {**kept, "panel": screen.panel.message, "here": True})
        return
    await screen.show(login_views.github_asking(pc.name))
    call, _ = once(ASKING, pc.name, lambda: pccall.call(pc, "github_login", 50))
    started = await asyncio.shield(call)
    log.info("github login on %s → %s", pc.name, "code" if started["code"] else "no code")
    if not started["code"]:
        return await screen.show(login_views.github_no_code(pc.name, started["screen"]))
    until = time.time() + VALID
    if await screen.show(login_views.github_code(pc.name, started["code"], until)):  # else he never saw it
        wait = {"chat": screen.panel.chat, "pc": pc.name, "code": started["code"], "until": until, "panel": screen.panel.message,
                "here": True}
        _keep(key, wait)
        background(report(screen, pc, wait), counts=True)  # not awaited: a restart of the bot does not wait for him


def _shown(code: str, screen: Screen) -> Screen:
    """The screen that has the code on its page now: a tap again has drawn it anew."""
    newer = SCREENS.get(code)
    return newer if newer and newer.panel is screen.panel else screen


def _note(key: str, code: str, screen: Screen) -> None:
    """Writes down whether he is still on the page of the code: a start of the bot must not draw over another one."""
    kept, here = _waits().get(key, {}), _shown(code, screen).current
    if kept.get("code") == code and kept["here"] != here:
        _keep(key, {**kept, "here": here})


async def _ask(pc: Entry, key: str, code: str, screen: Screen) -> dict:
    """One ask about the code, which takes up to 25 s. He may leave the page in that time, and a restart may come any moment."""
    asking = asyncio.ensure_future(pccall.call(pc, "github_result", 45, code=code))
    try:
        while not (await asyncio.wait({asking}, timeout=NOTE_EVERY))[0]:
            _note(key, code, screen)
        return asking.result()
    finally:
        asking.cancel()


async def report(screen: Screen, pc: Entry, wait: dict, resumed: bool = False) -> None:
    """Waits until he has entered the code, then says how it ended: in the panel, or beside it if he has moved on.
    resumed: the bot has been restarted since the code was shown."""
    key, code = f"{wait['chat']}:{wait['pc']}", wait["code"]
    end, answer = time.monotonic() + wait["until"] - time.time(), {"state": "pending"}
    try:
        while True:  # asked at least once: he may have entered it while the bot was down
            _note(key, code, screen)
            try:
                answer = await _ask(pc, key, code, screen)
            except Offline:
                answer = {"state": "pending", "silent": True}
                await asyncio.sleep(RETRY)
            except Exception as e:  # noqa: BLE001 - nobody waits for this task: without it the code would stand on the page for good
                answer = {"state": "failed", "screen": str(e) or type(e).__name__}
            if answer["state"] != "pending" or time.monotonic() >= end:
                break
    finally:
        _note(key, code, screen)        # also when the bot stops in the middle of an ask
    screen = _shown(code, screen)
    SCREENS.pop(code, None)
    state, user, shown = answer["state"], answer.get("user"), answer.get("screen", "")
    if _waits().get(key, {}).get("code") == code:  # a newer code of this PC stays
        _keep(key, None)
    log.info("github login on %s → %s%s", pc.name, state, " (the PC does not answer)" if answer.get("silent") else "")
    if answer.get("silent"):  # whether he has entered the code is not known: the GitHub page says it once the PC answers
        page = views.offline(pc.name, f"g:{views.tag(pc.name)}")
        note = f"✕ {views.bold(pc.name)} does not answer: whether the GitHub login worked is not known."
    else:
        if resumed and state != "ok" and time.time() >= wait["until"]:
            state = "pending"  # it ran out while the bot was down, and gh was ended by its time limit
        elif resumed and state == "gone":  # the PC has been restarted too: nothing newer took its place, so say what holds now
            with suppress(Offline, RuntimeError, TelegramError):
                await show(screen, pc)  # draws nothing when he has moved on
            return
        page = login_views.github_done(pc.name, state, user, shown)
        note = login_views.github_note(pc.name, state, user, shown)
    if screen.current or (state != "gone" and screen.panel.view != screen.view):
        await finish(screen, page, bad=True, note=(note, ()), life=0)


async def wake(app) -> None:
    """After a start of the bot: waits again for the codes that were waited for when it stopped."""
    # the pages he was not on first: what comes last is the newest screen of its chat
    for key, wait in sorted(_waits().items(), key=lambda item: item[1]["here"]):
        pc = pc_named(wait["pc"])
        if pc is None:  # not one of ours any more
            _keep(key, None)
            continue
        chat = panel_for(SimpleNamespace(chat_data=app.chat_data[wait["chat"]]), wait["chat"])
        screen = Screen(app.bot, chat, f"gl:{views.tag(pc.name)}")
        if not wait["here"] or wait.get("panel") != chat.message:  # he had moved on: the end comes beside the panel
            chat.seq, chat.view = chat.seq + 1, ""
        background(report(screen, pc, wait, resumed=True), counts=True)
