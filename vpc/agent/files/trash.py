"""The trash of the desktop, through GNOME's own program: so what is thrown away here also lies in the trash at the PC, and
the other way round. It needs the session bus, which `ctx.env()` names."""
import asyncio
import os
import re

from ...common.files.paths import shown
from ...common.protocol import VpcError

URI = re.compile(r"trash:///[^\s/]+")
LIST = ["list", "-h", "-u", "-a", "trash::orig-path,trash::deletion-date", "trash:///"]
# the date has no space in it, the path may hold anything, also what looks like a date
FORMS = [re.compile(form) for form in (r"trash::orig-path=(?P<path>.*) trash::deletion-date=(?P<date>\S+)",
                                       r"trash::deletion-date=(?P<date>\S+) trash::orig-path=(?P<path>.*)")]
WAIT = 100


async def _gio(ctx, *args: str) -> tuple[int, str, str]:
    env = await ctx.env() | {"LC_ALL": "C.UTF-8"}               # its words are read below
    return await ctx.run(["/usr/bin/gio", *args], timeout=WAIT, env=env)


def _why(err: str, otherwise: str) -> str:
    line = (err.strip().splitlines() or [otherwise])[0]
    return line.removeprefix("gio: ").rpartition(": ")[2][:200] or otherwise


async def trash(ctx, args) -> dict:
    items = args["items"]
    for item in items:
        if not os.path.normpath(item).strip("/"):
            raise VpcError("refused", "Not the whole disk.")
    _, _, err = await _gio(ctx, "trash", "--", *items)
    left = await asyncio.to_thread(lambda: [item for item in items if os.path.lexists(item)])
    if left:                            # what gio says of one of them; the others are in the trash
        name, done = shown(os.path.basename(left[0].rstrip("/"))), len(items) - len(left)
        if "internal mounts" in err or "not supported" in err:
            raise VpcError("refused", f"{name} lies on a disk without a trash. It can only be deleted for good.",
                           {"reason": "no_trash", "done": done})
        why = "permission" if "ermission denied" in err else ""
        raise VpcError("refused", "No permission." if why else f"{name}: {_why(err, 'it did not work')}",
                       {"done": done} | ({"reason": why} if why else {}))
    if err.strip() and len(items) == 1:
        raise VpcError("not_found", "It is not there any more.", {"reason": "gone"})
    return {"done": len(items)}


def _bytes(text: str) -> str:
    r"""gio writes every byte that is no plain letter as \xNN."""
    raw = re.sub(rb"\\x([0-9a-fA-F]{2})", lambda found: bytes([int(found[1], 16)]), text.encode())
    return raw.decode("utf-8", "replace")


def read(out: str) -> list[dict]:
    """The rows of `gio list`, the last thrown away first. The address is the key; it holds no line break and no tab."""
    rows = []
    for line in out.splitlines():
        uri, _, rest = line.partition("\t")
        size, _, rest = rest.partition("\t")
        kind, _, more = rest.partition("\t")
        if not URI.fullmatch(uri):
            continue
        told = next((found.groupdict() for form in FORMS if (found := form.fullmatch(more))), {"path": "", "date": ""})
        path = _bytes(told["path"])
        rows.append({"uri": uri, "name": os.path.basename(path) or uri[len("trash:///"):], "path": path,
                     "type": "dir" if kind == "(directory)" else "file", "size": int(size) if size.isdigit() else 0,
                     "deleted": told["date"]})
    return sorted(rows, key=lambda row: row["deleted"], reverse=True)


async def listed(ctx, args) -> dict:
    rc, out, err = await _gio(ctx, *LIST)
    if rc:
        raise VpcError("failed", f"The trash does not answer: {_why(err, 'no reason given')}")
    return {"rows": read(out)}


async def restore(ctx, args) -> dict:
    """Back to where it was. Never over something that has that name now."""
    uris = args["uris"]
    if not uris or not all(URI.fullmatch(uri) for uri in uris):
        raise VpcError("bad_args", "That does not lie in the trash.")
    for done, uri in enumerate(uris):
        rc, _, err = await _gio(ctx, "trash", "--restore", "--", uri)
        if rc:
            taken = "exists" in err
            raise VpcError("refused" if taken else "failed",
                           "There is something with that name in its old place." if taken else _why(err, "It did not work."),
                           {"done": done} | ({"reason": "exists"} if taken else {}))
    return {"done": len(uris)}


async def empty(ctx, args) -> None:
    rc, _, err = await _gio(ctx, "trash", "--empty")
    if rc:
        raise VpcError("failed", _why(err, "The trash could not be emptied."))
