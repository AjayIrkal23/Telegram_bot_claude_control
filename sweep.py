"""How messages leave the chat, so that one panel is all that stays: old panels, his commands and typed words, notes beside the panel.

One that Telegram does not take away now (its network was gone for a moment) is remembered in `panel.doomed` and goes with the next new panel.
"""
from __future__ import annotations

from telegram import ReplyKeyboardRemove
from telegram.error import BadRequest, Forbidden, TelegramError

from tasks import background, later

KEYBOARD_LINGER = 3.0            # how long the message that removes the old reply keyboard stays


async def remove(bot, chat: int, message: int) -> bool:
    """Deletes a message of the chat. Telegram refuses that after 48 hours: then the message only loses its buttons. False: try it again later."""
    try:
        try:
            await bot.delete_message(chat, message)
        except BadRequest:
            await bot.edit_message_text("An old message of this bot.", chat_id=chat, message_id=message)
    except (BadRequest, Forbidden):         # gone already, one of his own that is too old, or he has blocked the bot
        return True
    except TelegramError:
        return False
    return True


async def sweep(bot, panel, *messages: int) -> None:
    """Takes these out of the chat. While Telegram does not answer, the others are not even tried: each would wait for its own timeout."""
    for number, message in enumerate(messages):
        if not await remove(bot, panel.chat, message):
            panel.doomed += [m for m in messages[number:] if m not in panel.doomed]
            return panel.save()


async def dismiss(bot, panel, message: int) -> None:
    if message in panel.notices:
        panel.notices.remove(message)
        panel.save()
    await sweep(bot, panel, message)


def adopt(panel, message: int) -> None:
    """The message with the tapped button is the panel from now on. Under a note beside the panel it comes anew, and the note goes."""
    if message in panel.notices:
        panel.notices.remove(message)
        panel.move_down()
        panel.doomed.append(message)
    elif panel.message != message:  # an older panel, or one that another PC drew: the one there was goes with the next /start
        panel.move_down()
        panel.message = message


def left(app) -> None:
    """This PC stands by (contracts 26.2): no work draws into a page of its panels any more, its end comes as a message of its own, and a
    half-done login is given up."""
    for panel in [data["panel"] for data in app.chat_data.values() if "panel" in data]:
        waited, panel.seq, panel.view, panel.login = panel.login, panel.seq + 1, "", None
        if waited:
            panel.save()


async def clear_keyboard(bot, panel) -> None:
    """Takes the reply keyboard of before away, once: only a new message can do that, so one is sent and deleted again."""
    if panel.cleared:
        return
    try:
        sent = await bot.send_message(panel.chat, "Removing the old keyboard.", reply_markup=ReplyKeyboardRemove(),
                                      disable_notification=True)
    except TelegramError:
        return                              # with his next command
    panel.cleared = True
    background(later(KEYBOARD_LINGER, lambda: sweep(bot, panel, sent.message_id)))
