"""The way to the other PCs of this bot through the agent of Docketrun Assist on this one (contracts 26.7, 27.4).

A faster way only: every function answers within 5 s, and None (an empty list where a list is asked) when there is no agent, no link or an
older agent. The bot then does everything through Telegram alone.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable
from contextlib import suppress
from types import SimpleNamespace

import agent

log = logging.getLogger("claude-rc-bot")
WAIT = 5
agent.APP_WAIT.setdefault("peer_wait", 60)      # it answers after 50 s when nothing has come


async def _ask(cmd: str, args: dict | None = None):
    try:
        return await asyncio.wait_for(agent.vpc(cmd, args or {}), WAIT)
    except (RuntimeError, asyncio.TimeoutError, OSError):
        return None


async def rows() -> list[dict]:
    answer = await _ask("peers")
    found = answer.get("rows") if isinstance(answer, dict) else None
    return [r for r in found if isinstance(r, dict)] if isinstance(found, list) else []


async def home() -> str | None:
    """The page that lists this PC."""
    answer = await _ask("peers")
    return answer.get("home") if isinstance(answer, dict) else None


async def _leads_to(listed) -> bool:
    """Whether the one link that the app has under the name of `listed`, an entry of the bot's list, leads to the address of that entry. The app
    takes the name of a PC from that PC's own word (27.4): one that calls itself like another PC of this bot is not that one."""
    return [r.get("host") for r in await rows() if r.get("name") == listed.name] == [listed.host]


async def _is(pcs, sender) -> bool:
    return (listed := pcs.named(sender)) is not None and await _leads_to(listed)


async def _peer(entry, op: str, args: dict | None = None):
    from pcs import PCS         # here, as in `on_message`
    async def ask():
        if (listed := PCS.named(entry.name)) and not await _leads_to(listed):
            return None         # a PC that the bot's list does not name, such as one with another bot, is asked as what it calls itself
        return await _ask("peer", {"pc": entry.name, "op": op, "args": args or {}})
    with suppress(asyncio.TimeoutError):
        return await asyncio.wait_for(ask(), WAIT)      # both together


async def card(entry) -> dict | None:
    answer = await _peer(entry, "card")
    return answer if isinstance(answer, dict) else None


async def page(entry) -> dict | None:
    answer = await _peer(entry, "page")
    return answer if isinstance(answer, dict) else None


def figures(card) -> dict | None:
    """What the first page and /status show of the card of another PC (contracts 27.4), or None when one of these is missing or is not that: they
    go into the HTML as they are. `github` is only compared there. Nothing else of a card reaches a page, so that no card says how it is to be read."""
    def count(value) -> bool:
        return type(value) is int and 0 <= value < 10**6
    if not (isinstance(card, dict) and all(count(card.get(key)) for key in ("free_gb", "total_gb", "busy"))
            and "sessions" in card and (card["sessions"] is None or count(card["sessions"])) and type(card.get("logged_in")) is bool):
        return None
    return {key: card[key] for key in ("sessions", "free_gb", "total_gb", "busy", "logged_in", "github") if key in card}


def _folder(row) -> bool:
    """A key goes into a button and a label onto it, so only what agent.py `targets` builds."""
    return (isinstance(row, dict) and isinstance(row.get("key"), str) and re.fullmatch("in|[0-9a-f]{10}", row["key"]) is not None
            and isinstance(row.get("label"), str) and len(row["label"]) <= 255)


async def targets(entry) -> list | None:
    """The folders there into which files from the chat may go."""
    answer = await _peer(entry, "targets")
    if not isinstance(answer, list):
        return None
    return [{"key": row["key"], "label": row["label"]} for row in answer if _folder(row)][:40]


async def question(entry, chat: int, q: dict) -> bool | None:
    return True if await _peer(entry, "question", {"chat": chat, "question": q}) is True else None


async def lock_all(entry) -> dict | None:
    answer = await _peer(entry, "lock_all")
    return answer if isinstance(answer, dict) else None


async def tell(entry, update_id: int, panel: int | None) -> bool | None:
    """Something waits for that PC: it looks at once, and draws into the same message."""
    return True if await _peer(entry, "yours", {"update": update_id, "panel": panel}) is True else None


async def bye(entry) -> None:
    await _peer(entry, "bye")


async def state(info: dict) -> None:
    """`hosts`: where the bot's list has each PC, so that no PC of the app can take the name of another one (27.4)."""
    from pcs import PCS
    await _ask("bot_state", info | {"hosts": {e.name: e.host for e in PCS.all}})


async def claims() -> list[int]:
    """When the PCs that are reached say that they last began to listen."""
    online = [SimpleNamespace(name=r.get("name")) for r in await rows() if r.get("online")]
    cards = await asyncio.gather(*(card(e) for e in online))
    return [c["l"] for c in cards if c and isinstance(c.get("l"), int)]


async def linked() -> bool:
    return any(r.get("online") for r in await rows())


async def forget(name: str) -> bool | None:
    return True if await _ask("forget", {"name": name}) is True else None


async def watch(on: Callable[[dict], Awaitable[bool]], back: Callable[[], None] | None = None) -> None:
    """What other PCs say, for as long as the bot runs. `on` answers True when it has done it; else it is tried again beside the
    reading, so that a `forget` that Telegram does not take holds nothing else up. `back`: the agent is there again."""
    lost, later = False, set()

    async def done(message: dict) -> bool:
        try:
            return await on(message)
        except Exception:  # noqa: BLE001 - one bad message must not end the watching
            log.exception("a message of another PC was not done: %s", message.get("op"))
            return True

    async def until_done(message: dict) -> None:
        while True:
            await asyncio.sleep(WAIT)
            if await done(message):
                return

    def there() -> None:
        nonlocal lost
        if lost and back:
            back()
        lost = False

    try:
        while True:
            # before the wait, which ends after 50 s when nothing comes: until it is told anew which bot runs here, the agent refuses the
            # questions of the other PCs, and none of them offers this one for a file
            if lost and await _ask("peers") is not None:
                there()
            try:
                message = await agent.vpc("peer_wait", {})
            except (RuntimeError, OSError):
                lost = True
                await asyncio.sleep(WAIT)
                continue
            there()
            if not isinstance(message, dict):
                await asyncio.sleep(1)      # nothing came; an agent that answers at once must not make this spin
            elif not await done(message):
                task = asyncio.create_task(until_done(message))
                later.add(task)
                task.add_done_callback(later.discard)
    finally:
        for task in later:
            task.cancel()


async def _forget(bot, owner: int, pcs, name: str, asked: float | None) -> bool:
    """A `forget` of this PC's app: the PC of that name comes off the list. A PC that has taken the name of a removed one stays: the app takes
    a PC off by its name, so the removed one is meant (27.8). Each ask is carried out once, because the agent hands the name out for as long as
    any PC of it is listed, also when the mark of the removed one has left the list. False: try again."""
    import board
    done = json.loads(pcs.book and pcs.book.note("forget_done") or "{}")        # name -> the last ask of it that was carried out
    if asked and done.get(name) == asked:
        return True
    if pcs.named(name) is None and not await pcs.refresh(bot, owner, force=True):
        return False            # "not on the list" counts only for a list that was read
    if entry := pcs.named(name):
        try:
            rows = await board.raw(bot, owner)
        except board.Refused:
            rows = []           # the names that stand in have no marks
        if rows is None:
            return False
        taken_over = any(ident != entry.id and board.name_of(rows, ident) == name for ident in board.gone(rows))
        if not taken_over and not await board.forget(bot, owner, entry.id):
            return False
    if pcs.book:
        pcs.book.note("forget_done", json.dumps(done | {name: asked}))
    return True


def on_message(app, pcs, wake: asyncio.Event) -> Callable[[dict], Awaitable[bool]]:
    """The `on` of `watch` (contracts 26.7). The listener reads who was heard from `app.bot_data["heard"]`."""

    async def on(message: dict) -> bool:
        import ui       # here: what runs without python-telegram-bot imports this module
        op, args, owner = message.get("op"), message.get("args"), ui.owner()
        args = args if isinstance(args, dict) else {}
        if op == "forget":
            return await _forget(app.bot, owner, pcs, args.get("name"), args.get("at"))
        # `from` is the name that the app has for the PC whose key the link has proved. Whether it is the PC of that name of this bot, the address says.
        sender = message.get("from")
        if not await _is(pcs, sender):
            if op == "question" and not (await pcs.refresh(app.bot, owner, force=True) and await _ask("peers")):
                return False            # as for `forget`: refused only by a list that was read, here also by that of the app
            if not await _is(pcs, sender):
                log.warning("%r of a PC that calls itself %r was not taken: it is not that PC of this bot", op, sender)
                return True
        if op == "question":
            import files_kept
            import pcs as own
            chat, question = args.get("chat"), None
            if type(chat) is int and chat in ui.ALLOWED:
                question = files_kept.from_peer(chat, args.get("question"), sender)
            if question is None:
                log.warning("a question about files from %r was not kept", sender)
                return True
            await own.call("keep_files", chat=chat, question=question)
            if question["state"] == "done":     # saved or cancelled over there: the first page here offers it no longer
                import panel
                kept = panel.panel_for(SimpleNamespace(chat_data=app.chat_data[chat]), chat)
                files_kept.answered(kept, question["id"])
                kept.save()
        if op == "yours" and isinstance(args.get("panel"), int):
            import panel
            kept = panel.panel_for(SimpleNamespace(chat_data=app.chat_data[owner]), owner)
            kept.message = args["panel"]
            kept.save()
        app.bot_data.setdefault("heard", []).append((sender, op))
        wake.set()
        return True

    return on
