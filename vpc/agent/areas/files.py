"""Files as the user (contracts 10.3, 15). The rules stand in vpc/common/files, which vpc-root uses for rfiles.*; what
needs the desktop session stands in vpc/agent/files. Everything that touches the disk runs in a thread or a process."""

import asyncio
import os
import stat

from ...common import files
from ...common.files.paths import errors, shown
from ...common.protocol import VpcError
from ..config import read_json
from ..env import in_thread
from ..files import places, preview, trash


def _by(function):
    """An action whose arguments are those of the shared function."""
    async def handler(ctx, args):
        return await in_thread(lambda: function(**args))
    return handler


def _worker_env() -> dict:
    """For the process behind a job: where the user's own `fd` and `rg` may lie, and nothing else of the agent."""
    home = os.path.expanduser("~")
    return {"HOME": home, "LANG": "C.UTF-8", "PATH": f"/usr/bin:/bin:{home}/.local/bin:{home}/.cargo/bin"}


def _job(ctx, title: str, command) -> dict:
    argv, parse = command
    return {"job": ctx.jobs.command(title, argv, parse, _worker_env())["id"]}


def _names(items: list[str]) -> str:
    first = shown(os.path.basename(items[0].rstrip("/"))) if items else ""
    return first if len(items) < 2 else f"{first} and {len(items) - 1} more"


async def copy(ctx, args):
    return _job(ctx, f"Copy {_names(args['items'])}", files.copy_command(**args))


async def move(ctx, args):
    return _job(ctx, f"Move {_names(args['items'])}", files.copy_command(**args, move=True))


async def search(ctx, args):
    return _job(ctx, f"Search for {args['q'][:60]}", files.search_command(**args))


async def du(ctx, args):
    return _job(ctx, f"Sizes in {shown(os.path.basename(args['path'].rstrip('/')) or '/')}", files.du_command(**args))


async def upload(ctx, args):
    return await ctx.transfer.upload(**args)


def _wanted(items: list[str]) -> tuple[str | None, list[str]]:
    """(the path when it is one plain file, else None; what goes into a zip). Looked at now, while the page still listens:
    later a fault is only a download that breaks off."""
    with errors():
        if len(items) == 1:
            path = os.path.realpath(items[0])       # a link stands for what it leads to
            found = os.stat(path)
            if stat.S_ISREG(found.st_mode):
                if not os.access(path, os.R_OK):
                    raise PermissionError(13, "Permission denied")
                return path, []
            if not stat.S_ISDIR(found.st_mode):
                raise VpcError("refused", "That is not a normal file.")
            items = [path]
        else:
            for item in items:
                os.lstat(item)
            # as with one: a zip holds no links, and two chosen ones would make an empty one
            items = [os.path.realpath(item) if os.path.islink(item) else item for item in items
                     if os.path.exists(item) or not os.path.islink(item)]
            if not items:
                raise FileNotFoundError(2, "links that lead nowhere")
    if not all(os.path.normpath(item).strip("/") for item in items):
        raise VpcError("refused", "Not the whole disk.")
    return None, items


async def download(ctx, args):
    items = args["items"]
    if not items:
        raise VpcError("bad_args", "Nothing to download.")
    name = shown(os.path.basename(items[0].rstrip("/"))) or "disk"
    one, inside = await in_thread(_wanted, items)
    offer = ctx.app.transfers.offer
    if one:
        return offer(ctx, name, items, path=one) | {"name": name}
    name = f"{name}.zip" if len(items) == 1 else f"{shown(os.path.basename(os.path.dirname(items[0]))) or 'files'}.zip"

    async def zipped(write):
        await asyncio.to_thread(files.zip_to, write, inside)
    return offer(ctx, name, items, writer=zipped) | {"name": name}


async def tops(ctx, args):
    """`chat`, when there are any: the folders that he has opened for files from the chat (contracts 22.4)."""
    found = await in_thread(places.places, ctx.config.get("projects_roots") or [])
    kept = await in_thread(read_json, os.path.join(ctx.app.state_dir, "chat-folders.json"), {})
    folders = kept.get("folders") if isinstance(kept, dict) else None       # a damaged file must not take the places away
    chat = [shown(path) for path in folders if isinstance(path, str)] if isinstance(folders, list) else []
    return found | ({"chat": chat} if chat else {})


HANDLERS = {
    "files.list": _by(files.list), "files.stat": _by(files.stat), "files.read": _by(files.read),
    "files.mkdir": _by(files.mkdir), "files.rename": _by(files.rename),
    "files.delete": _by(files.delete), "files.chmod": _by(files.chmod), "files.places": tops,
    "files.preview": preview.preview, "files.copy": copy, "files.move": move, "files.search": search, "files.du": du,
    "files.trash": trash.trash, "files.trash_list": trash.listed, "files.restore": trash.restore,
    "files.trash_empty": trash.empty, "files.upload": upload, "files.download": download,
}
