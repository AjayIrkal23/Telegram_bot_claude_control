"""The trash of the desktop, through GNOME's own program: so what is thrown away here also lies in the trash at the PC, and
the other way round. It needs the session bus, which `ctx.env()` names."""
import contextlib
import errno
import json
import os
import re
from urllib.parse import unquote_to_bytes

from ...common.files.paths import absolute, errors, explain, shown
from ...common.protocol import VpcError
from ..env import in_thread
from . import turn, uri

URI = re.compile(r"trash:///[^\s/]+")
LIST = ["list", "-h", "-u", "-a", "trash::orig-path,trash::deletion-date", "trash:///"]
# the date has no space in it, the path may hold anything, also what looks like a date; a damaged note has only one of them
FORMS = [re.compile(form) for form in (r"trash::orig-path=(?P<path>.*) trash::deletion-date=(?P<date>\S+)",
                                       r"trash::deletion-date=(?P<date>\S+) trash::orig-path=(?P<path>.*)",
                                       r"trash::orig-path=(?P<path>.*)", r"trash::deletion-date=(?P<date>\S+)")]
WAIT = 80               # seconds; the page waits 90
BATCH = 100             # names for one call of gio: the kernel lets one command line be only so long
MOST = 4_000_000        # characters of the list: an answer of the PC holds 8 MiB
NO_TRASH = ("internal mounts", "not supported", "trash directory", "toplevel directory", "across filesystem")
DISK, RIGHTS = (errno.ENOSPC, errno.EDQUOT, errno.EROFS), (errno.EACCES, errno.EPERM)   # what gio passes on from the kernel


async def _gio(ctx, *args: str, wait: int = WAIT) -> tuple[int, str, str]:
    env = await ctx.env() | {"LC_ALL": "C.UTF-8", "LANGUAGE": "C"}      # its words are read below
    return await ctx.run(["/usr/bin/gio", *args], timeout=wait, env=env)


def _why(err: str, otherwise: str) -> str:
    lines = err.strip().splitlines()
    line = next((line for line in lines if line.startswith("gio: ")), lines[0] if lines else "")     # else a warning of GLib
    return line.removeprefix("gio: ").rpartition(": ")[2][:200] or otherwise


def _kernel(said: str, numbers: tuple) -> VpcError | None:
    """The refusal of the kernel at the end of a line, as every file operation says it."""
    ends = [line.rpartition(": ")[2] for line in said.splitlines()]
    return next((explain(OSError(number, "")) for number in numbers if os.strerror(number) in ends), None)


def _stays(left: str, said: str, done: int) -> VpcError:
    """Why gio left this one where it is. It says one line for each that failed: "gio: <address>: <why>"."""
    name = shown(os.path.basename(left))
    line = next((line for line in said.splitlines() if f"{uri(left)}: " in line), said.strip())
    no_trash = {"reason": "no_trash", "done": done}         # with it the page offers to delete for good
    if os.strerror(errno.ENAMETOOLONG) in line:             # the note beside it is called <name>.trashinfo
        return VpcError("refused", f"{name} has a name that is too long for the trash. It can only be deleted for good.", no_trash)
    known = _kernel(line, DISK)
    if not known and any(words in line for words in NO_TRASH):
        return VpcError("refused", f"{name} lies on a disk without a trash. It can only be deleted for good.", no_trash)
    known = known or _kernel(line, RIGHTS) or VpcError("refused", f"{name}: {_why(line, 'it did not work')}")
    return VpcError(known.code, known.msg, known.extra | {"done": done})


def _there(path: str) -> bool:
    """Also when he may not look: nobody has thrown it away then."""
    try:
        os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:
        return True
    return True


async def trash(ctx, args) -> dict:
    # "link/" would throw away what the link leads to; gio names "//x" as "/x"
    items = ["/" + os.path.normpath(item).lstrip("/") for item in args["items"]]
    if not items:
        raise VpcError("bad_args", "Nothing to throw away.")
    if "/" in items:
        raise VpcError("refused", "Not the whole disk.")
    if not await in_thread(lambda: any(map(_there, items))):
        raise VpcError("not_found", "It is not there any more.", {"reason": "gone"})
    said = ""
    async with turn(ctx.app, "trash"):
        # A look first: while no desktop watches the trash, its service leaves out for good what came back and goes again
        # before anybody has looked. Without the service the trash itself still works.
        with contextlib.suppress(VpcError):
            await _gio(ctx, *LIST, wait=10)
        for start in range(0, len(items), BATCH):
            said += (await _gio(ctx, "trash", "--", *items[start:start + BATCH]))[2]
    left = await in_thread(lambda: [item for item in items if _there(item)])
    if left:                            # what gio says of one of them; the others are in the trash
        raise _stays(left[0], said, len(items) - len(left))
    return {"done": len(items)}


def _bytes(text: str) -> str:
    r"""gio writes every byte that is no plain letter as \xNN. The result goes back to the same bytes as a path."""
    return os.fsdecode(re.sub(rb"\\x([0-9a-fA-F]{2})", lambda found: bytes([int(found[1], 16)]), text.encode()))


def _lines(out: str):
    """(address, size, kind, old place, date) of each row of `gio list`. The address holds no line break and no tab."""
    for line in out.splitlines():
        item, _, rest = line.partition("\t")
        size, _, rest = rest.partition("\t")
        kind, _, more = rest.partition("\t")
        if not URI.fullmatch(item):
            continue
        told = next((found.groupdict() for form in FORMS if (found := form.fullmatch(more))), {})
        yield item, size, kind, _bytes(told.get("path", "")), told.get("date", "")


def _name(item: str, path: str) -> str:
    """Of one whose old place nobody knows, the name that it has in the trash."""
    return shown(os.path.basename(path) or os.fsdecode(unquote_to_bytes(item[len("trash:///"):])))


def read(out: str) -> list[dict]:
    """The rows of the app, the last thrown away first."""
    rows = [{"uri": item, "name": _name(item, path), "path": shown(path),
             "type": "dir" if kind == "(directory)" else "file", "size": int(size) if size.isdigit() else 0,
             "deleted": date} for item, size, kind, path, date in _lines(out)]
    return sorted(rows, key=lambda row: row["deleted"], reverse=True)


async def _list(ctx) -> str:
    rc, out, err = await _gio(ctx, *LIST)
    if rc:
        raise VpcError("failed", f"The trash does not answer: {_why(err, 'no reason given')}")
    return out


def _fitting(rows: list[dict]) -> dict:
    """As many as one answer holds; with `total` when that is not all."""
    length = 0
    for count, row in enumerate(rows):
        length += len(json.dumps(row))
        if length > MOST:
            return {"rows": rows[:count], "total": len(rows)}
    return {"rows": rows}


async def listed(ctx, args) -> dict:
    out = await _list(ctx)
    return await in_thread(lambda: _fitting(read(out)))


def _ready(place: str) -> bool:
    """False when the old place has something again. The folder of it is made when it has gone."""
    if os.path.lexists(place):
        return False
    with errors():
        os.makedirs(os.path.dirname(place), exist_ok=True)
    return True


async def _back(ctx, item: str, path: str | None) -> None:
    gone = VpcError("failed", "It does not lie in the trash any more.", {"reason": "gone"})
    if path is None:
        raise gone
    if not path:
        raise VpcError("failed", "Its old place is not known.")
    taken = VpcError("refused", "There is something with that name in its old place.", {"reason": "exists"})
    if not await in_thread(_ready, absolute(path)):
        raise taken
    # not `gio trash --restore`: that of Ubuntu 22.04 puts "ä" back as "\xc3\xa4"
    rc, out, err = await _gio(ctx, "move", "-i", "-T", "--", item, path)
    if out.strip():                     # -i: it asks before it overwrites, gets no answer, and leaves both
        raise taken
    if rc and _kernel(err, (errno.ENOENT,)):        # girni's own clock empties the trash too
        raise gone
    if rc:
        raise _kernel(err, DISK + RIGHTS) or VpcError("failed", _why(err, "It did not work."))


async def restore(ctx, args) -> dict:
    """Back to where it was. Never over something that has that name now."""
    uris = list(dict.fromkeys(args["uris"]))
    if not uris or not all(URI.fullmatch(uri) for uri in uris):
        raise VpcError("bad_args", "That does not lie in the trash.")
    async with turn(ctx.app, "trash"):          # two at once could both find the same old place free
        out = await _list(ctx)
        places = await in_thread(lambda: {item: path for item, _, _, path, _ in _lines(out)})
        for done, item in enumerate(uris):
            try:
                await _back(ctx, item, places.get(item))
            except VpcError as error:
                raise VpcError(error.code, error.msg, error.extra | {"done": done}) from None
    return {"done": len(uris)}


async def empty(ctx, args) -> None:
    async with turn(ctx.app, "trash"):          # not under one that is on its way back
        before = await _list(ctx)
        rc, _, err = await _gio(ctx, "trash", "--empty")
        if rc:
            raise VpcError("failed", _why(err, "The trash could not be emptied."))
        after = await _list(ctx)
    # gio says nothing of what it could not delete; what was thrown away meanwhile is no fault
    left = await in_thread(lambda: _both(before, after))
    if left:
        what = f"{len(left)} things" if len(left) > 1 else left[0]
        raise VpcError("failed", f"{what} could not be deleted.", {"left": len(left)})


def _both(before: str, after: str) -> list[str]:
    """The names of what stands in both lists."""
    there = {item for item, *_ in _lines(before)}
    return [row["name"] for row in read(after) if row["uri"] in there]
