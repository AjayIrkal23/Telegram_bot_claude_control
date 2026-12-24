"""Files as the user (contracts 10.3, 15). The rules stand in vpc/common/files, which vpc-root uses for rfiles.*; what needs
the desktop session stands in vpc/agent/files. Everything that touches the disk runs in a thread or in a process."""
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


def _one_file(items: list[str]) -> str | None:
    """Its path when it is one plain file; a link stands for what it leads to."""
    if len(items) != 1:
        return None
    path = os.path.realpath(items[0])
    with errors():
        found = os.stat(path)
        if stat.S_ISREG(found.st_mode):
            if not os.access(path, os.R_OK):        # now, while the page still listens, not as a broken download
                raise PermissionError(13, "Permission denied")
            return path
        if not stat.S_ISDIR(found.st_mode):
            raise VpcError("refused", "That is not a normal file.")
    return None


async def download(ctx, args):
    items = args["items"]
    if not items:
        raise VpcError("bad_args", "Nothing to download.")
    name, one = shown(os.path.basename(items[0].rstrip("/"))) or "disk", await in_thread(_one_file, items)
    offer = ctx.app.transfers.offer
    if one:
        return offer(ctx, name, items, path=one) | {"name": name}
    inside = [os.path.realpath(items[0])] if len(items) == 1 else items
    name = f"{name}.zip" if len(items) == 1 else f"{shown(os.path.basename(os.path.dirname(items[0]))) or 'files'}.zip"

    async def zipped(write):
        await asyncio.to_thread(files.zip_to, write, inside)
    return offer(ctx, name, items, writer=zipped) | {"name": name}


async def tops(ctx, args):
    """`chat`, when there are any: the folders that he has opened for files from the chat (contracts 22.4)."""
    found = await in_thread(places.places, ctx.config.get("projects_roots") or [])
    allowed = await in_thread(read_json, os.path.join(ctx.app.state_dir, "chat-folders.json"), {})
    return found | ({"chat": [shown(path) for path in allowed["folders"]]} if allowed.get("folders") else {})


HANDLERS = {
    "files.list": _by(files.list), "files.stat": _by(files.stat), "files.read": _by(files.read),
    "files.write": _by(files.write), "files.mkdir": _by(files.mkdir), "files.rename": _by(files.rename),
    "files.delete": _by(files.delete), "files.chmod": _by(files.chmod), "files.places": tops,
    "files.preview": preview.preview, "files.copy": copy, "files.move": move, "files.search": search, "files.du": du,
    "files.trash": trash.trash, "files.trash_list": trash.listed, "files.restore": trash.restore,
    "files.trash_empty": trash.empty, "files.upload": upload, "files.download": download,
}
