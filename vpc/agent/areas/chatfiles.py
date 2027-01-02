"""Files and the chat (contracts 22.4, 22.5): which folders take files from it, sending files into it, and looking
through the files of this PC from the chat while he allows it.

Whoever holds only his Telegram session reaches `chat_files`. So vpc-root is asked before each request and each message
with files, and once a second while one is on its way: when his yes is over, the program that sends is ended."""
import os
import threading
import weakref

import chatfiles  # the bot's own module, which lies beside the package vpc

from ...common.files.paths import errors, shown
from ...common.files.telegram import albums
from ...common.protocol import VpcError
from .. import chatsend
from ..chatlook import Look
from ..config import read_json, write_json
from ..env import in_thread

_looks: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()         # app -> Look
_sending: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()       # app -> {(locks, *paths): id of the job}
_writing = threading.Lock()


# looking, from the chat

async def _allowed(ctx) -> tuple[Look | None, dict]:
    now = await ctx.root.read("chat")
    if not now["until"]:
        _looks.pop(ctx.app, None)
        return None, now
    look = _looks.get(ctx.app)
    if look is None or look.word != now["word"]:                        # what an earlier yes has shown means nothing
        look = _looks[ctx.app] = Look(now["word"], ctx.config)
    return look, now


async def chat_files(ctx, args: dict) -> dict:
    look, now = await _allowed(ctx)
    if look is None:
        return {"until": None}
    do, page, word, until = args.get("do"), args.get("page") or 0, args.get("id"), now["until"]
    if type(page) is not int or do not in ("open", "mark", "clear", "send"):
        raise VpcError("bad_args", "That was no request.")
    if do == "send":
        return await _send_marked(ctx, look, now["locks"], args.get("chat"))
    if do == "mark":
        return {"until": until, **await in_thread(look.mark, look.path(word))}
    if do == "clear":
        look.marked.clear()
    return {"until": until, **await in_thread(look.view, None if word is None else look.path(word), page)}


async def allowed_until(ctx, args: dict) -> dict:
    """For the page in the app, which would forget it with its next start."""
    return {"until": (await ctx.root.read("chat"))["until"]}


async def _send_marked(ctx, look: Look, locks: str, chat) -> dict:
    if look.sending:
        raise VpcError("busy", "They are on their way already.")
    if not look.marked:
        raise VpcError("bad_args", "Nothing is marked.")

    async def still() -> bool:
        """Not by its word: when he allows it for longer meanwhile, that is another yes, and nothing has ended."""
        now = await ctx.root.read("chat")
        return bool(now["until"]) and now["locks"] == locks
    look.sending, going = True, list(look.marked)       # what he marks from here on is not part of this
    try:
        out = await chatsend.post(ctx, going, still, chat)
        for path in set(going) - set(out.pop("left")):
            look.marked.pop(path, None)
    finally:
        look.sending = False
    try:
        same, now = await _allowed(ctx)
        until = now["until"] if same is look else None  # with it the chat offers "Try again", which needs these marks
    except VpcError:
        until = None                                    # what went is still said when vpc-root is away by now
    return {"until": until, **out}


# sending, from the app

async def to_chat(ctx, args: dict) -> dict:
    """Unlocked only. It goes on when the app is closed, and ends with Lock everything."""
    items = list(dict.fromkeys(args["items"]))
    if not items:
        raise VpcError("bad_args", "No file is chosen.")
    locks = (await ctx.root.read("chat"))["locks"]      # first: a Lock everything during what follows stops it
    if not ctx.unlocked:                                # and one just before it has changed `locks` already
        raise VpcError("locked", f"{ctx.pc} is locked.")
    chatsend.program(ctx)
    _, large, failed = await in_thread(albums, items)
    if large or failed:
        raise VpcError("refused", f"Not through the chat: {chatsend.names(large + failed)}. It takes files of up to "
                                  "50 MB, no empty files and no folders. Download it with the app.",
                       {"names": large + failed})
    ctx.logs_later = True

    async def still() -> bool:
        return (await ctx.root.read("chat"))["locks"] == locks

    async def work(job) -> None:
        out = await chatsend.post(ctx, items, still,
                                  tell=lambda done: job.update(done / len(items), f"{done} of {len(items)}"))
        if missed := out["too_large"] + out["failed"]:
            raise VpcError("failed", f"{out['sent']} of {len(items)} sent. Not sent: {chatsend.names(missed)}. "
                                     f"{out['why'] or 'The chat takes files of up to 50 MB.'}")
    # the same once more while it runs: the answer to his first tap got lost, or he tapped on another device too
    jobs, key = ctx.app.jobs.all, (locks, *items)
    running = _sending[ctx.app] = {one: job for one, job in _sending.get(ctx.app, {}).items()
                                   if job in jobs and jobs[job]["state"] == "running"}
    if key not in running:
        running[key] = ctx.jobs.start(f"Send {len(items)} file{'s' * (len(items) != 1)} to the chat", work)["id"]
    return {"job": running[key]}


# the folders that take files

async def folder(ctx, args: dict) -> dict:
    """Allows a folder or takes that back. Answers with all that are allowed."""
    def change() -> list[str]:
        path, on = args["path"], args["on"]
        file, real = os.path.join(ctx.app.state_dir, "chat-folders.json"), chatfiles.fit(path)
        if on and not real:
            raise VpcError("refused", "Files from the chat do not go there: it is hidden, or no folder of yours.")
        with _writing, errors():                        # errors: a full disk is said, not only logged
            saved = read_json(file, {})
            found = saved.get("folders") if isinstance(saved, dict) else None   # a damaged file is written anew
            kept = [one for one in found if isinstance(one, str)] if isinstance(found, list) else []
            gone = [one for one in kept if path in (one, shown(one))]   # the page has only the shown name
            if on or not gone:      # one of the list that has become a link goes alone, not with what it leads to
                gone.append(real)
            kept = [one for one in kept if one not in gone] + [real] * on
            write_json(file, {"folders": kept})
        return kept
    return {"folders": [shown(path) for path in await in_thread(change)]}


async def caps(ctx) -> dict:
    return {"chat": bool(ctx.config.get("bot"))}


HANDLERS = {"files.to_chat": to_chat, "chat.folder": folder, "chat.files": allowed_until}
CTL = {"chat_files": chat_files}
