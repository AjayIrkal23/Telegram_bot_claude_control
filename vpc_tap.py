"""The buttons under the messages that vpc-root sends (contracts 16, ui-chat.md 4). They act at once, because there it is urgent; the two
that shut a door for him too ask first. None gives access."""
from __future__ import annotations

import re
from contextlib import suppress

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup, Update
from telegram.error import TelegramError
from telegram.ext import ContextTypes

import assist
import views
import vpc_views
from lockall import lock_all
from marks import MARKS
from panel import notify, panel_for
from pcs import Entry
from ui import allowed, pc_tagged
from vpc_calls import ASK, change

POPUP = 200         # characters that Telegram takes in a popup
WORD = re.compile(r"[A-Za-z0-9_-]{1,64}")
TAIL = {"deny": (1,), "remove": (1,), "notme": (2,), "loginoff": (0, 1), "closedoor": (0, 1)}   # parts after the PC
SIGNED_OUT = "Signed out. This password lets nobody in any more."
COMES_BACK = " Your own browsers come back with a new password or by number."
TRUST_ENDED = "Signed out. {pc} takes no web login of another PC any more."     # its password is another PC's
OLD = "You have set a new password since. This message is about the one before; nothing was changed."
# kind -> (ctl request, the question, the button that does it, what the message says then, the button that leaves it as it is)
ASKED = {"loginoff": ("login_off", "Switch the web login of {pc} off? This also signs out your own browsers that came in with it.",
                      "Switch the password off", "The web login of {pc} is off.", "Keep it on"),
         "closedoor": ("close_door", "Close the browser door of {pc}? Your own browsers are out too.", "Close the browser door",
                       "The browser door of {pc} is closed. Open it again in the app.", "Keep it open")}


def _parts(data: str) -> tuple[str, str, list[str]] | None:
    """(kind, tag of the PC, what follows it); None for anything that is not one of these buttons."""
    head, *rest = data.split(":")
    if head != "vpc" or len(rest) < 2 or not all(rest[:2]):
        return None
    kind, tag, *tail = rest
    if kind == "lock":
        return (kind, tag, tail) if not tail else None
    if len(tail) not in TAIL.get(kind, ()):
        return None
    device_of_all = kind == "notme" and not tail[0]      # the login as a whole has no device
    words = tail[1:] if device_of_all else tail
    if not all(WORD.fullmatch(part) for part in words) or (kind == "notme" and not tail[1].isdigit()):
        return None
    return kind, tag, tail


async def on_vpc_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not await allowed(update):
        return

    async def popup(text: str, alert: bool = True) -> bool:
        with suppress(TelegramError):
            await q.answer(text[:POPUP] or None, show_alert=alert)
            return True
        return False

    async def say(text: str, rows: tuple = ()) -> None:
        """Telegram takes a popup only for some seconds, and a PC may take longer; a long one it cuts. He must not be left without."""
        if not await popup(text) or len(text) > POPUP:
            await notify(ctx.bot, panel_for(ctx, q.message.chat.id), views.esc(text), rows)

    if (found := _parts(q.data or "")) is None:
        return await say("That button is from before.")
    kind, tag, tail = found
    if (pc := pc_tagged(tag)) is None:
        return await say("That PC is not in your list any more.")
    if kind == "lock":     # whichever PC sent the message: every PC that is reached
        done, unsure, missed, other_bot, trouble = found = await lock_all(ctx.bot)
        rows = vpc_views.locked(pc.name, *found, MARKS.new("vk", pc.name))[1][:-1]      # the buttons of /lock, without its way back
        return await say(" ".join([f"Locked: {views.some(done, vpc_views.MOST)}." if done else "Nothing was locked.", *vpc_views.still_open(unsure, missed),
                                   *(f"{name} uses another bot: send /lock there." for name in other_bot), *trouble]), rows)
    if kind in ASKED and not tail:
        return await _ask(q, popup, pc, kind)
    if kind in ASKED:
        said = MARKS.take(tail[0], kind, pc.name)
        if said == "used":
            return await popup("Done already.", False)
        if said != "ok":
            return await _ask(q, popup, pc, kind, "That question is old. Here it is again.")
    await _act(q, popup, say, pc, kind, tail)


async def _ask(q, popup, pc: Entry, kind: str, words: str = "") -> None:
    _, question, label, _, keep = ASKED[kind]
    rows = [[Btn(label, callback_data=f"vpc:{kind}:{views.tag(pc.name)}:{MARKS.new(kind, pc.name)}", api_kwargs={"style": "danger"})],
            [Btn(keep, callback_data="k")]]
    await popup(words, bool(words))     # a tap is answered once
    with suppress(TelegramError):
        await q.edit_message_text(f"{views.bold(pc.name)}\n{views.esc(question.format(pc=pc.name))}", parse_mode="HTML",
                                  reply_markup=InlineKeyboardMarkup(rows))


async def _act(q, popup, say, pc: Entry, kind: str, tail: list[str]) -> None:
    if kind == "deny":
        cmd, args = "deny_web", {"req": tail[0]}
    elif kind == "remove":
        cmd, args = "remove", {"device": tail[0]}
    elif kind == "notme":
        cmd, args = "not_me", {**({"device": tail[0]} if tail[0] else {}), "round": int(tail[1])}
    else:
        cmd, args = ASKED[kind][0], {}
    try:
        answer = await change(pc, cmd, ASK, args)[0]
    except Exception as e:  # noqa: BLE001 - the message and its buttons stay, to be tried again
        return await say(str(e) or type(e).__name__)
    shut = kind == "deny" and isinstance(answer, dict) and answer.get("login_shut")
    done = answer.get("done") if kind == "notme" and isinstance(answer, dict) else None
    if done == "already":
        return await popup("Done already.")
    text, new_password = {"deny": "Refused.", "remove": "Removed."}.get(kind, ""), False
    if kind in ASKED:
        text = ASKED[kind][3].format(pc=pc.name)
    if done == "old":
        text = OLD
    elif done == "now" and answer.get("trust_ended"):     # a new password here would bring nobody back
        text = TRUST_ENDED.format(pc=pc.name)
    elif done == "now" or shut:
        text, new_password = SIGNED_OUT + (COMES_BACK if done == "now" else ""), True
    await popup("Signed out." if new_password else text)
    rows = [[Btn("OK", callback_data="k")]]
    if new_password and (url := (await assist.app(pc))("app")):
        rows.insert(0, [views.web("Set a new one", url, "primary")])
    lines = [text]
    if text in ("Refused.", "Removed."):     # the next day this alone does not say what: the first line of the message stays above it
        said = (getattr(q.message, "text", None) or "").split("\n")     # a message that is too old to be handed out has none
        lines = [*[line for line in (said[1:] if said[0] == pc.name else said)[:1] if line], text]
    with suppress(TelegramError):     # deleted meanwhile
        await q.edit_message_text("\n".join([views.bold(pc.name), *map(views.esc, lines)]), parse_mode="HTML",
                                  reply_markup=InlineKeyboardMarkup(rows))
