"""All that one PC of his may ask another (contracts 27.4); whatever else it sends is `unknown`. `card`, `page`,
`targets`, `lock_all` and `gone` are answered here, `yours`, `bye` and `question` go to the bot. Nothing here opens
anything."""
import asyncio
import logging
import os
import re

import account  # the bot's own module: who is signed in to Claude
import chatfiles  # the bot's own module: the folders into which files from the chat may go

from ..common import page
from ..common.protocol import VpcError
from . import config as settings
from .context import Ctx
from .system import live, slow

LOCKS_ALONE, LOCKS_SHARED, HOUR, GIB = 6, 3, 3600, 2**30
log = logging.getLogger("vpc.agent")


def bot_of(card: dict, peer) -> dict | None:
    """The bot of `peer` as its last card says it. An agent that has just started has not heard of its bot yet, and that card
    counts for CARD_EVERY: then it is the id that the list keeps, which no empty bot replaces (27.4)."""
    bot = card.get("bot")
    if card and bot is None and peer.bot_id:
        bot = {"id": peer.bot_id, "state": "none"}
    return {key: bot.get(key) for key in ("id", "username", "state")} if isinstance(bot, dict) else None


def for_root(links, host: str, card: dict) -> dict:
    """A card as vpc-root gets it, which judges a new name by the PCs that are joined and does not know the bot's list. So
    a name that this list gives to another address stays out here, and every new one until the bot has told its list: the
    name of before stands in its place, and all else of the card counts."""
    name, before, listed = card.get("name"), links.name(host), links.bot.get("hosts")
    unheard = listed is None and bool(links.app.config.get("bot"))
    if name == before or not isinstance(name, str) or not (unheard or (listed or {}).get(name, host) != host):
        return card
    log.warning("%s calls itself %r, which %s", before, name[:40], "waits for the list of the bot" if unheard else "is another PC")
    return {**card, "name": before}


class Answers:
    def __init__(self, links):
        self.links, self.app = links, links.app
        self.locks: dict[str, list] = {}

    async def answer(self, host: str, op: str, args: dict):
        work = {"card": self.card, "page": self.page, "targets": self.targets, "lock_all": self.lock_all,
                "gone": self.gone, "yours": self.yours, "bye": self.bye, "question": self.question}.get(op)
        if not work:
            raise VpcError("unknown", "This PC does not know that.")
        return await work(host, args)

    def _peer(self, host: str):
        return next((peer for peer in self.links.listed() if peer.host == host), None)

    async def card(self, asker: str, args: dict) -> dict:
        app, config, bot = self.app, self.app.config, self.links.bot
        sessions, login = await asyncio.gather(slow._claude(Ctx(app)), asyncio.to_thread(account.current))
        memory = live.meminfo()     # memory, as `agent.info` of the own PC: the first page words both as "X of Y GB free"
        others = [{"name": pc.name, "host": pc.host, "system": pc.system, "shared": pc.shared,
                   **({"bot_id": pc.bot_id} if pc.bot_id else {})}
                  for pc in (*self.links.listed(), *self.links.others()) if pc.host != asker]
        wake, listened = config.get("wake_mac"), bot.get("l")
        return {"name": app.pc, "host": config["host"], "shared": app.shared, "system": "linux",
                **page.look(app.pc, app.shared), **({"wake": wake} if isinstance(wake, str) else {}),
                "bot": {key: bot[key] for key in ("id", "username", "state")} if bot.get("id") else None,
                "others": others, "sessions": sessions, "free_gb": round(memory.get("MemAvailable", 0) / GIB),
                "total_gb": round(memory.get("MemTotal", 0) / GIB),
                "busy": min(100, round(100 * os.getloadavg()[0] / (os.cpu_count() or 1))),
                "build": str(settings.page(config).get("build") or ""), "logged_in": login != account.LOGGED_OUT,
                "chat": bool(bot.get("listening")), **({"l": listened} if type(listened) is int else {})}

    async def page(self, asker: str, args: dict) -> dict:
        return {"host": self.app.config["host"], "up": not self.app.off and self.app.door.links > 0}

    async def targets(self, asker: str, args: dict) -> list:
        rows = await asyncio.to_thread(chatfiles.targets)
        peer = self._peer(asker)
        if not peer or peer.shared:         # a shared PC learns no folder name of his
            rows = [row for row in rows if row["key"] == chatfiles.FIRST]
        return [{"key": row["key"], "label": row["label"]} for row in rows]

    async def lock_all(self, asker: str, args: dict) -> dict:
        app, peer = self.app, self._peer(asker)
        shared = not peer or peer.shared
        now = app.clock.mono()
        times = self.locks[asker] = [t for t in self.locks.get(asker, ()) if now - t < HOUR]
        unlocked = bool(app.relock.open) or any(session.unlocked for session in app.sessions.values())
        if len(times) >= (LOCKS_SHARED if shared else LOCKS_ALONE) and (shared or not unlocked):
            raise VpcError("busy", "That was asked often enough for one hour.")
        times.append(now)
        locked, missed = [], []
        try:
            await app.root.call("admin", cmd="lock_all")
            locked.append(app.pc)
        except VpcError:
            missed.append(app.pc)
        if shared:
            try:
                await app.root.call("notice", kind="away", view="pcs", tag="pcs", silent=False, locked_by=asker,
                                    text=f"{self.links.name(asker)} locked your PCs.")
            except VpcError as error:
                app.log.warning("the phones were not told of a lock (%s)", error.code)
        if not args.get("relayed") and self.links.listing() == app.config["host"]:
            await self._relay(asker, locked, missed)
        return {"locked": locked, "missed": missed}

    async def _relay(self, asker: str, locked: list, missed: list) -> None:
        """The listing PC passes a lock on to its other peers. One that is passed on goes no further, so each speaks for
        itself alone: whatever names it gives, its answer counts for the PC that was asked, by the name on the list here."""
        others = [peer for peer in self.links.listed() if peer.host != asker]
        answers = await asyncio.gather(*(self.links.ask(peer.host, "lock_all", {"relayed": True}, 3)
                                         for peer in others), return_exceptions=True)
        for peer, answer in zip(others, answers):
            done = answer.get("locked") if isinstance(answer, dict) and not answer.get("missed") else None
            (locked if done and isinstance(done, list) else missed).append(peer.name)

    async def gone(self, asker: str, args: dict) -> bool:
        await self.app.root.call("peer_gone", host=asker, keep=args.get("keep") is True)
        return True

    async def yours(self, asker: str, args: dict) -> bool:
        update, panel = args.get("update"), args.get("panel")
        if type(update) is not int or not (panel is None or type(panel) is int):
            raise VpcError("bad_args", "update, panel: numbers.")
        if (asker, update) in self.links.box.seen:
            return True
        await self.links.box.ask_bot({"from": self.links.name(asker), "op": "yours",
                                      "args": {"update": update, "panel": panel}})
        self.links.box.seen.append((asker, update))
        return True

    async def bye(self, asker: str, args: dict) -> bool:
        return await self.links.box.ask_bot({"from": self.links.name(asker), "op": "bye", "args": {}})

    async def question(self, asker: str, args: dict) -> bool:
        """Data only: it is kept for the bot and starts nothing."""
        chat, question = args.get("chat"), args.get("question")
        mine, peer = self.links.bot.get("id"), self._peer(asker)
        theirs = bot_of(self.links.cards.get(asker, {}), peer) if peer else None    # taken off: its link lives a moment longer
        # Only the word of that PC: the bot here looks itself whether the sender is one of its PCs (peerway.on_message).
        if not mine or not theirs or theirs["id"] != mine:
            raise VpcError("refused", "Only a PC of the same bot asks that.")
        ident = question.get("id") if isinstance(question, dict) else None
        if type(chat) is not int or not (isinstance(ident, str) and re.fullmatch("[0-9a-f]{8}", ident)):
            raise VpcError("bad_args", "chat, question.")
        self.links.box.question(asker, {"from": self.links.name(asker), "op": "question",
                                        "args": {"chat": chat, "question": question}})
        return True
