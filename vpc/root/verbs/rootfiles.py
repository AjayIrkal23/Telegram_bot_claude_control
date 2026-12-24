"""rfiles.*: the shared file code of vpc/common/files, run by root. Paths, names, links and races are its business; here
stand the threads, the jobs and the two streams (contracts 8, 15)."""
import asyncio
import os
import stat

from vpc.common import files
from vpc.common.files.paths import absolute, errors, shown
from vpc.common.protocol import VpcError

PIECE = 256 * 1024
DOWNLOAD, UPLOAD = 60, 3600             # seconds in which the browser has to begin; the upload may wait in its queue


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
    return await _start(rctx, f"Search {args['q']}", files.search_command(**args))


async def du(rctx, args: dict, secret: dict) -> dict:
    return await _start(rctx, f"Sizes in {shown(args['path'])}", files.du_command(**args))


# downloads

def _what(items: list[str]) -> tuple[str, int | None, list[str]]:
    """(name, size or None for a zip, the items)."""
    if not items:
        raise VpcError("bad_args", "Nothing is chosen.")
    with errors():
        if len(items) > 1:
            for item in items:
                os.lstat(absolute(item))
            return "files.zip", None, items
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
    rctx.answer({"size": size})
    if size is None:
        await rctx.pieces(writer, lambda write: files.zip_to(write, items))
        return
    loop = asyncio.get_running_loop()

    async def pass_on(data: bytes) -> None:
        writer.write(data)
        await writer.drain()                    # raises once the connection was cut, which also ends the thread

    def write(data: bytes) -> None:
        asyncio.run_coroutine_threadsafe(pass_on(data), loop).result()
    await loop.run_in_executor(None, files.file_to, write, items[0], size)


# uploads

async def upload(rctx, args: dict, secret: dict) -> dict:
    """Says from where the body goes on, and refuses now what cannot be saved. Asking alone leaves no file behind."""
    def look() -> int:
        there = files.Upload(**args)
        try:
            if not there.offset:
                os.unlink(there.part, dir_fd=there.folder)
            return there.offset
        finally:
            there.close()
    offset = await asyncio.to_thread(look)
    return {"token": rctx.ticket("rfiles.upload", args, UPLOAD), "offset": offset}


async def _whole(work, *args, late=None, **more):
    """A step on the disk is never left alone in its thread: when the lock cuts us, we wait for its end. Else the file
    would be closed under it, and its next write could go into another file with the same number."""
    running = asyncio.ensure_future(asyncio.to_thread(work, *args, **more))
    try:
        return await asyncio.shield(running)
    except asyncio.CancelledError:
        await asyncio.wait({running})
        if late and not running.exception():
            late(running.result())
        raise


async def receive(rctx, args: dict, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    there = await _whole(files.Upload, late=lambda made: made.close(), **args)
    try:
        rctx.answer({"offset": there.offset})
        while there.offset < there.size and (data := await reader.read(PIECE)):
            await _whole(there.write, data)
        rctx.answer(await _whole(there.finish))
    except VpcError as error:
        rctx.refuse(error)
    finally:
        there.close()
