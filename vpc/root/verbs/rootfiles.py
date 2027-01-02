"""rfiles.*: the shared file code of vpc/common/files, run by root. Paths, names, links and races are its business; here
stand the threads, the jobs and the two streams (contracts 8, 15)."""
import asyncio
import contextlib
import os
import stat
from concurrent.futures import ThreadPoolExecutor

from vpc.common import files
from vpc.common.files.checksum import SHAPE, kept
from vpc.common.files.paths import absolute, errors, shown
from vpc.common.protocol import VpcError

from .. import tickets
from . import uploadnotes

PIECE = 256 * 1024
# seconds in which the browser has to begin; an upload may wait in its queue for hours (contracts 22.6)
DOWNLOAD, UPLOAD = 60, 12 * 3600
# seconds of counting the checksum beside each piece, and at the end, before the agent stops waiting for the answer
ALONG, PATIENCE = 0.05, 60
# A download holds its thread for as long as the other side reads: not one of those that run the commands of vpc-root
_OUT = ThreadPoolExecutor(max_workers=64, thread_name_prefix="out")
_coming: dict[asyncio.Task, tuple] = {}     # uploads on their way: task -> which one it is
_sums: dict = {}                            # what has been counted of part files whose upload may go on


def plain(work):
    """The verb of an action that is one call of the shared code."""
    async def verb(rctx, args: dict, secret: dict):
        return await asyncio.to_thread(work, **args)
    return verb


async def _start(rctx, title: str, command: tuple) -> dict:
    argv, parse = command
    return {"job": (await rctx.job(title, argv, parse=parse))["id"]}


def _names(items: list[str]) -> str:
    first = shown(os.path.basename(os.path.normpath(items[0]))) if items else ""
    return first if len(items) < 2 else f"{first} and {len(items) - 1} more"


async def copy(rctx, args: dict, secret: dict) -> dict:
    return await _start(rctx, f"Copy {_names(args['items'])}", files.copy_command(**args))


async def move(rctx, args: dict, secret: dict) -> dict:
    return await _start(rctx, f"Move {_names(args['items'])}", files.copy_command(**args, move=True))


async def search(rctx, args: dict, secret: dict) -> dict:
    return await _start(rctx, f"Search for {args['q'][:60]}", files.search_command(**args))


async def du(rctx, args: dict, secret: dict) -> dict:
    name = shown(os.path.basename(args["path"].rstrip("/")) or "/")
    return await _start(rctx, f"Sizes in {name}", files.du_command(**args))


# downloads

def _what(items: list[str]) -> tuple[str, int | None, list[str]]:
    """(name, size or None for a zip, the items)."""
    if not items:
        raise VpcError("bad_args", "Nothing is chosen.")
    with errors():
        if len(items) > 1:
            for item in items:
                if not os.path.normpath(absolute(item)).rstrip("/"):
                    raise VpcError("refused", "Not the whole disk.")
                os.lstat(item)
            folder = shown(os.path.basename(os.path.dirname(os.path.normpath(items[0]))))
            return f"{folder or 'files'}.zip", None, items          # as files.download names it
        path = os.path.realpath(absolute(items[0]))                 # in a zip a link itself is left out
        if path == "/":
            raise VpcError("refused", "Not the whole disk.")
        found, name = os.stat(path), shown(os.path.basename(os.path.normpath(items[0])))
    if stat.S_ISREG(found.st_mode):
        return name, found.st_size, [path]
    if stat.S_ISDIR(found.st_mode):
        return f"{name}.zip", None, [path]
    raise VpcError("refused", "That is not a normal file.")


async def download(rctx, args: dict, secret: dict) -> dict:
    name, _, _ = await asyncio.to_thread(_what, args["items"])
    return {"token": rctx.ticket("rfiles.download", args, DOWNLOAD), "name": name}


async def send(rctx, args: dict, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    _, size, items = await asyncio.to_thread(_what, args["items"])
    # files of /proc and /sys say 0 or 4096 whatever they hold, and only reading tells
    if size == 0 or (size is not None and items[0].startswith("/sys/")):
        text = await asyncio.to_thread(files.unsized, items[0])
        rctx.answer({"size": len(text)})
        writer.write(text)
        await writer.drain()
        return
    rctx.answer({"size": size})
    if size is None:
        await rctx.pieces(writer, lambda write: files.zip_to(write, items))
        return
    loop = asyncio.get_running_loop()

    async def pass_on(data: bytes) -> None:
        writer.write(data)
        await writer.drain()                    # raises once the connection was cut, which also ends the thread

    def write(data: bytes) -> None:
        tickets.from_thread(loop, pass_on(data))
    await loop.run_in_executor(_OUT, files.file_to, write, items[0], size)


# uploads

def _which(device: str, args: dict) -> tuple:
    """The same file of the same device. Not `overwrite`: who is asked about his own file may say Replace."""
    return device, args["dir"], args["name"], args["size"], args["mtime"]


def _part(there: files.Upload) -> str:
    return os.path.join(os.path.dirname(there.path), there.part)


async def upload(rctx, args: dict, secret: dict) -> dict:
    """Says from where the body goes on, and refuses now what cannot be saved. Asking alone leaves no file behind.
    Who asks again for the same file has lost his line: the old body, which may still seem to be on its way and holds
    the part file, is cut first. And it may have come through, with only the answer lost."""
    notes, which = uploadnotes.of(rctx.core), _which(rctx.device, args)
    old = [task for task, other in _coming.items() if other == which]
    for task in old:
        task.cancel()
    if old and (await asyncio.wait(old, timeout=5))[1]:     # a large file is on its last way to a slow disk
        raise VpcError("busy", "This file is being uploaded already.")
    done = notes.saved.get(which)
    if done and await asyncio.to_thread(uploadnotes.same, *done):
        return {"token": rctx.ticket("rfiles.upload", {**args, "done": done}, UPLOAD), "offset": args["size"]}

    def look() -> tuple[int, str]:
        there = files.Upload(**args)
        try:
            if not there.offset:
                os.unlink(there.part, dir_fd=there.folder)
            return there.offset, _part(there)
        finally:
            there.close()
    offset, part = await asyncio.to_thread(look)
    if offset:
        notes.came(rctx.core, part)
    return {"token": rctx.ticket("rfiles.upload", args, UPLOAD), "offset": offset}


async def _whole(work, *args, late=None, **more):
    """A step on the disk is never left alone in its thread: when the lock cuts us, we wait for its end. Else the file
    would be closed under it, and its next write could go into another file with the same number."""
    running = asyncio.ensure_future(asyncio.to_thread(work, *args, **more))
    try:
        return await asyncio.shield(running)
    except asyncio.CancelledError:
        while not running.done():           # also when it is cut a second time
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.wait({running})
        if late and not running.exception():
            late(running.result())
        raise


async def drop(core, sid: str, about: dict) -> bool:
    """He stopped an upload as root: its part goes at once (contracts 22.1), also one that is still being written."""
    core.sessions.need(core.sessions.get(sid).device)
    which = tuple(about.get(key) for key in ("dir", "name", "size", "mtime"))
    if [type(value) for value in which] != [str, str, int, int]:
        raise VpcError("bad_args", "That names no upload.")
    part = await asyncio.to_thread(files.part_path, *which)
    if running := [task for task, other in _coming.items() if other[1:] == which]:
        for task in running:
            task.cancel()
        await asyncio.wait(running, timeout=5)
    await uploadnotes.throw(core, part)
    return True


async def receive(rctx, args: dict, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    args = dict(args)
    done, want = args.pop("done", None), args.pop("sum", None)
    if want is not None and not SHAPE.fullmatch(want):
        raise VpcError("bad_args", "That is no sum.")
    if done and await asyncio.to_thread(uploadnotes.same, *done):
        rctx.answer({"offset": args["size"]})
        proven = uploadnotes.of(rctx.core).proven.get(_which(rctx.device, args))
        rctx.answer({"saved": shown(done[0]), **({"checked": True} if want and want == proven else {})})
        return
    there = await _whole(files.Upload, late=lambda made: made.close(), **args)
    core, notes, part = rctx.core, uploadnotes.of(rctx.core), _part(there)
    which = _coming[asyncio.current_task()] = _which(rctx.device, args)
    notes.came(core, part)
    try:
        rctx.answer({"offset": there.offset})
        total, key = kept(_sums, there) if want else (None, None)

        def take(data: bytes) -> None:
            there.write(data)
            if total:                           # also what an earlier try has brought, a little at a time
                total.read(there.fd, there.offset, ALONG)
        while there.offset < there.size and (data := await reader.read(PIECE)):
            await _whole(take, data)
        if total and there.offset == there.size:
            if not await _whole(total.read, there.fd, there.size, PATIENCE):
                rctx.answer({"offset": there.size})      # the next try goes on counting
                return
            _sums.pop(key, None)
            if total.hex() != want:
                there.drop()
                notes.gone(core, part)
                raise VpcError("failed", "What has arrived is not what was sent. It was thrown away.",
                               {"reason": "sum"})
        mark = uploadnotes.mark(os.fstat(there.fd))

        def over(said: dict) -> None:
            if "saved" in said:
                notes.through(core, part, which, there.path, mark, want)
        said = await _whole(there.finish, late=over)
        over(said)
        rctx.answer({**said, "checked": True} if want and "saved" in said else said)
    except VpcError as error:
        rctx.refuse(error)
    finally:
        _coming.pop(asyncio.current_task(), None)
        there.close()
        if part in notes.parts:                 # its day begins when the line broke
            notes.came(core, part)
