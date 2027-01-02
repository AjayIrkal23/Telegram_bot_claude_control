"""What the chat shows of a PC that does not listen (contracts 26.6, ui-chat.md 2): it does not answer, what can be done then, and
taking it off the list. A request for another PC is never carried out here."""
from __future__ import annotations

from contextlib import suppress
from types import SimpleNamespace

from telegram.error import TelegramError

import board
import guard_ui
import home_ui
import peerway
import ui
import whose
from marks import MARKS
from panel import Screen, finish, panel_for
from pcs import PCS, Entry
from sweep import adopt
from views import bold, button, esc, tag

AWAY = "{pc} does not answer. It may be off or without network."
MAYBE = "What you tapped may or may not have been done there. Look when it is back."
ASK_OFF = ("Take {pc} off the list? {pc} and your other PCs no longer know each other. Somebody who has it can still read this chat with "
           "the bot's token; to shut it out for good, get a new token.")


def away(entry: Entry, maybe: bool) -> tuple[str, list]:
    t = tag(entry.name)
    lines = [bold(entry.name), "✕ " + esc(AWAY.format(pc=entry.name)), *([MAYBE] if maybe else [])]
    return "\n".join(lines), [[button("↻ Try again", f"xr:{t}", "primary")], [button("Take it off the list", f"xq:{t}")],
                              [button("‹ PCs", "h")]]


def nothing_locked(entry: Entry) -> tuple[str, list]:
    """`/lock` here, on a PC without the app, while the one that has it does not come (contracts 26.6). Only that one was asked, so
    only that one is said not to answer."""
    rows = away(entry, False)[1]
    rows[0] = [button("↻ Try again", f"xr:{tag(entry.name)}")]     # one blue button: the lock is the next step
    head = f"✕ Nothing is locked: {PCS.me.name} has no app and {entry.name} does not answer."
    return "\n".join([bold("Lock everything"), esc(head)]), [[button(f"Lock {entry.name}", f"vpc:lock:{tag(entry.name)}", "primary")], *rows]


async def absent(app, update, entry: Entry) -> None:
    """In the place of `entry`, which did not take a request: he is told, and nothing is done."""
    owner = update.effective_chat.id
    panel = panel_for(SimpleNamespace(chat_data=app.chat_data[owner]), owner)
    query, message = update.callback_query, update.message
    if query:
        with suppress(TelegramError):       # the tap may be too old by now: the page has the news
            await query.answer(AWAY.format(pc=entry.name)[:200])
        # a message of vpc-root and an alert of Face Guard keep their text and buttons
        data = query.data or ""
        if not (data.startswith("vpc:") or data.startswith("fg:") and not guard_ui._panel_pc(query.message)):
            adopt(panel, query.message.message_id)
    else:
        panel.move_down()
    screen = Screen(app.bot, panel, f"xr:{tag(entry.name)}")
    lock = message is not None and whose.command(update) == "lock"
    await screen.show(nothing_locked(entry) if lock else away(entry, whose.changes(update, bool(panel.login)) is not None))


async def again(screen: Screen, pc: Entry) -> None:
    """[Try again]: it reaches that PC, which draws its own page."""
    await home_ui.pc_page(screen, pc)


async def ask_off_list(screen: Screen, pc: Entry) -> None:
    mark = MARKS.new("xf", pc.name)
    await screen.show((f"{bold(pc.name)}\n{esc(ASK_OFF.format(pc=pc.name))}",
                       [[button("Take it off", f"xf:{tag(pc.name)}:{mark}", "danger")], [button("‹ Back", "h")]]))


async def off_list(screen: Screen, pc: Entry, mark: str) -> None:
    said = MARKS.take(mark, "xf", pc.name)
    if said != "ok":
        await screen.toast("Done already." if said == "used" else "That question is old. Here it is again.", alert=said != "used")
        return await (home_ui.home(screen) if said == "used" else ask_off_list(screen, pc))
    owner = ui.owner()                          # whose chat holds the list: in another one there is nothing to mark
    if not await board.forget(screen.bot, owner, pc.id):
        failed = (f"{bold(pc.name)}\n✕ Telegram did not take that. Try again.",
                  [[button("↻ Try again", f"xq:{tag(pc.name)}", "primary")], [button("‹ PCs", "h")]])
        return await finish(screen, failed, bad=True, wait=False)      # also when he has gone elsewhere: he takes it for done
    with suppress(TelegramError):
        await PCS.refresh(screen.bot, owner, force=True)
    # The app takes a PC off by its name: with a newer PC of that name on the list, that one would leave it (27.8).
    if not any(e.name == pc.name and e.id != pc.id for e in PCS.all):
        await peerway.forget(pc.name)            # the list of the app, on this PC
    mine = getattr(screen.bot, "id", None)
    there = [r["name"] for r in await peerway.rows() if mine and r.get("bot_id") and r["bot_id"] != mine]
    note = [f"{pc.name} is off the list.", *(f"At {name} it has to be done there, because it uses another bot." for name in there)]
    await _first_page(screen, "\n".join(note))


async def _first_page(screen: Screen, said: str) -> None:
    """The first page with what was done. He may tap on before it is drawn: then it is said beside the panel."""
    drawn, show = [], screen.show

    async def counted(page: tuple[str, list], **how) -> bool:
        drawn.append(await show(page, **how))
        return drawn[-1]

    screen.show = counted
    if screen.current:
        await home_ui.home(screen, note=said)
    if not any(drawn):
        await finish(screen, (esc(said), []), wait=False)


ROUTES = {"xq": (ask_off_list, 0), "xf": (off_list, 1), "xr": (again, 0)}
