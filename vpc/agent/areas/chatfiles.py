"""Files and the chat (contracts 22.4, 22.5): which folders take files from it, sending files into it, and looking
through the files of this PC from the chat while he allows it.

Whoever holds only his Telegram session reaches `chat_files`. So vpc-root is asked before each request and each message
with files, and once a second while one is on its way: when his yes is over, the program that sends is ended."""
import asyncio
import json
import os
import sys
import threading
import weakref
from pathlib import Path

import chatfiles  # the bot's own module, which lies beside the package vpc

from ...common import mask
from ...common.files.paths import shown
from ...common.files.telegram import POST, albums
from ...common.protocol import VpcError
from ..chatlook import Look
from ..config import read_json, testing, write_json
from ..env import in_thread, run

OVER = "Stopped: it is not allowed any more."
HANDED_ON = ("HOME", "USER", "LOGNAME", "SHELL", "LANG", "PATH", "XDG_RUNTIME_DIR")
_looks: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()         # app -> Look
_writing = threading.Lock()


# looking, from the chat

async def _allowed(ctx) -> tuple[Look | None, int | None]:
    now = await ctx.root.read("chat")
    if not now["until"]:
        _looks.pop(ctx.app, None)
        return None, None
    look = _looks.get(ctx.app)
    if look is None or look.word != now["word"]:                        # what an earlier yes has shown means nothing
        look = _looks[ctx.app] = Look(now["word"], ctx.config)
    return look, now["until"]


async def chat_files(ctx, args: dict) -> dict:
    look, until = await _allowed(ctx)
    if look is None:
        return {"until": None}
    do, page, word = args.get("do"), args.get("page") or 0, args.get("id")
    if type(page) is not int or do not in ("open", "mark", "clear", "send"):
        raise VpcError("bad_args", "That was no request.")
    if do == "send":
        return await _send_marked(ctx, look, args.get("chat"))
    if do == "mark":
        return {"until": until, **await in_thread(look.mark, look.path(word))}
    if do == "clear":
        look.marked.clear()
    return {"until": until, **await in_thread(look.view, None if word is None else look.path(word), page)}


async def allowed_until(ctx, args: dict) -> dict:
    """For the page in the app, which would forget it with its next start."""
    return {"until": (await ctx.root.read("chat"))["until"]}


async def _send_marked(ctx, look: Look, chat) -> dict:
    if look.sending:
        raise VpcError("busy", "They are on their way already.")
    if not look.marked:
        raise VpcError("bad_args", "Nothing is marked.")

    async def still() -> bool:
        return (await ctx.root.read("chat"))["word"] == look.word
    look.sending = True
    try:
        out = await _post(ctx, list(look.marked), still, chat)
        left = out.pop("left")
        look.marked = {path: size for path, size in look.marked.items() if path in left}
    finally:
        look.sending = False
    return {"until": (await _allowed(ctx))[1], **out}


# sending

def _program(ctx) -> tuple[list[str], dict]:
    """The bot's program and its environment. The token is read now, from the bot's own .env, and kept nowhere."""
    file = (ctx.config.get("bot") or {}).get("env")
    found = chatfiles.settings(Path(file)) if file else {}
    given = {key: found.get(key, "") for key in ("TELEGRAM_BOT_TOKEN", "ALLOWED_USER_IDS")}
    if not all(given.values()):
        raise VpcError("not_supported", f"There is no bot on {ctx.pc} that could send them.")
    if testing() and ctx.config.get("bot_api"):
        given["TELEGRAM_API"] = ctx.config["bot_api"]
    own = {key: os.environ[key] for key in HANDED_ON if key in os.environ}
    program = Path(chatfiles.__file__).with_name("agent.py")
    return [sys.executable, "-E", "-s", "-B", str(program)], own | given | {"PC_NAME": ctx.pc}


async def _message(ctx, group: list[str], chat) -> dict:
    """The answer of the bot's program for one message with files."""
    argv, env = _program(ctx)
    request = json.dumps({"op": "send_files", "args": {"paths": group, "chat": chat}})
    _, out, _ = await run(argv, request, POST + 60, env)
    try:
        answer = json.loads(out.splitlines()[-1])
    except (IndexError, ValueError):
        answer = {"error": "The program of the bot gave no answer."}
    if "ok" not in answer:
        raise VpcError("failed", str(answer.get("error"))[:300])
    return answer["ok"]


async def _while(still, work) -> dict:
    """The result of `work`, which is ended as soon as it is not allowed any more, or nobody can say so."""
    task = asyncio.ensure_future(work)
    try:
        while not (await asyncio.wait({task}, timeout=1))[0]:
            if not await still():
                raise VpcError("locked", OVER)
        return task.result()
    finally:
        if not task.done():
            task.cancel()
            await asyncio.wait({task})


async def _post(ctx, paths: list[str], still, chat=None, tell=lambda done: None) -> dict:
    """Message by message. `left`: the paths of those that did not go and could be tried again."""
    groups, large, failed = await in_thread(albums, paths)
    out = {"sent": 0, "too_large": large, "failed": failed, "why": "", "left": []}
    going = [path for group in groups for path in group]
    for start in range(0, len(going), 5):       # an audit line holds five entries, and every path has to be in one
        some = {"items": going[start:start + 5]}
        await ctx.root.log("use", {"act": "files.to_chat", "args": mask.args("files.to_chat", some)})
    over = False
    for group in groups:
        answer = {"sent": 0, "failed": [shown(os.path.basename(path)) for path in group], "why": OVER}
        try:
            over = over or not await still()
            if not over:
                answer = await _while(still, _message(ctx, group, chat))
        except VpcError as error:
            over, answer["why"] = error.code == "locked", error.msg
        out["sent"] += answer["sent"]
        out["failed"] += answer["failed"]
        out["why"] = answer["why"] or out["why"]
        out["left"] += [path for path in group if shown(os.path.basename(path)) in answer["failed"]]
        tell(out["sent"])
    return out


async def to_chat(ctx, args: dict) -> dict:
    """From the unlocked app. It goes on when the app is closed, and ends with Lock everything."""
    items = list(dict.fromkeys(args["items"]))
    _program(ctx)
    _, large, failed = await in_thread(albums, items)
    if large or failed:
        raise VpcError("refused", f"Not through the chat: {', '.join(large + failed)}. It takes files of up to 50 MB "
                                  "and no folders. Download it with the app.", {"names": large + failed})
    locks = (await ctx.root.read("chat"))["locks"]
    ctx.logs_later = True

    async def still() -> bool:
        return (await ctx.root.read("chat"))["locks"] == locks

    async def work(job) -> None:
        out = await _post(ctx, items, still,
                          tell=lambda done: job.update(done / len(items), f"{done} of {len(items)}"))
        if out["failed"]:
            names = ", ".join(out["failed"])
            raise VpcError("failed", f"{out['sent']} of {len(items)} sent. Not sent: {names}. {out['why']}".strip())
    return {"job": ctx.jobs.start(f"Send {len(items)} file{'s' * (len(items) != 1)} to the chat", work)["id"]}


# the folders that take files

async def folder(ctx, args: dict) -> dict:
    """Allows a folder or takes that back. Answers with all that are allowed."""
    def change() -> list[str]:
        file, real = os.path.join(ctx.app.state_dir, "chat-folders.json"), chatfiles.fit(args["path"])
        if args["on"] and not real:
            raise VpcError("refused", "Files from the chat do not go there: it is hidden, or no folder of yours.")
        with _writing:
            kept = [path for path in read_json(file, {}).get("folders", []) if path not in (args["path"], real)]
            kept += [real] if args["on"] else []
            write_json(file, {"folders": kept})
        return kept
    return {"folders": [shown(path) for path in await in_thread(change)]}


async def caps(ctx) -> dict:
    return {"chat": bool(ctx.config.get("bot"))}


HANDLERS = {"files.to_chat": to_chat, "chat.folder": folder, "chat.files": allowed_until}
CTL = {"chat_files": chat_files}
