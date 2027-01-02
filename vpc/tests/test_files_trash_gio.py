"""What the trash does with the words of gio: those of GLib (libgio 2.72 and newer), told by a stand-in, because a full disk
or a disk without a trash cannot be had in a test."""
import asyncio

import pytest

from vpc.agent.files import trash
from vpc.common.protocol import VpcError


class Ctx:
    """The desktop of a German user; gio says `said` and, with `done`, the item is gone."""

    def __init__(self, said: str, rc: int = 1, done=None):
        self.said, self.rc, self.done, self.seen, self.app = said, rc, done, {}, self

    async def env(self):
        return {"LANGUAGE": "de_DE:en"}

    async def run(self, argv, env, **more):
        self.seen = env
        if self.done and argv[1] == "trash":
            self.done.unlink()
        return self.rc, "", self.said


@pytest.mark.parametrize(("said", "reason"), [
    ("Unable to find or create trash directory /mnt/d/.Trash-1000 to trash /mnt/d/f", "no_trash"),
    ("Unable to create trash directory /mnt/d/.Trash-1000: Permission denied", "no_trash"),
    ("Unable to find toplevel directory to trash /mnt/d/f", "no_trash"),
    ("Unable to trash file /mnt/d/f across filesystem boundaries", "no_trash"),
    ("Trashing on system internal mounts is not supported", "no_trash"),
    ("Unable to create trashing info file for f: No space left on device", "full"),
    ("Unable to trash file /mnt/d/f: Disk quota exceeded", "full"),
    ("Unable to create trash directory /mnt/d/.Trash-1000: Read-only file system", "permission"),
    ("Error trashing file /mnt/d/f: Operation not permitted", "permission"),
    ("Unable to trash file /mnt/d/f: Permission denied", "permission")])
def test_why_gio_could_not_throw_it_away(tmp_path, said, reason):
    item = tmp_path / "f"
    item.touch()
    ctx = Ctx(f"gio: file:///elsewhere: No such file or directory\ngio: file://{item}: {said}\n")
    with pytest.raises(VpcError) as caught:
        asyncio.run(trash.trash(ctx, {"items": [str(item)]}))
    assert caught.value.code in ("refused", "failed") and caught.value.extra == {"reason": reason, "done": 0}
    assert ctx.seen["LC_ALL"] == "C.UTF-8" and ctx.seen["LANGUAGE"] == "C"      # its words are read


def test_a_warning_of_gio_is_no_missing_file(tmp_path):
    item = tmp_path / "f"
    item.touch()
    ctx = Ctx("(gio:7): GLib-GIO-WARNING **: 10:00:00.000: something of no matter\n", rc=0, done=item)
    assert asyncio.run(trash.trash(ctx, {"items": [str(item)]})) == {"done": 1}


def test_the_reason_is_not_a_warning_that_stands_before_it(tmp_path):
    item = tmp_path / "f"
    item.touch()
    ctx = Ctx(f"(gio:7): GLib-GIO-WARNING **: 10:00: of no matter\ngio: file://{item}: Something of its own\n")
    with pytest.raises(VpcError) as caught:
        asyncio.run(trash.trash(ctx, {"items": [f"/{item}"]}))              # "//x" is the same place as "/x"
    assert caught.value.msg == "f: Something of its own"
    assert trash._why(ctx.said, "") == "Something of its own"


def test_a_row_of_gio_is_read_in_either_order():
    line = "trash:///a\t5\t(regular)\t"
    path, date = "trash::orig-path=/home/x/a trash::deletion-date=z\\x0ab\\xc3\\xa4", "trash::deletion-date=2026-12-23T09:52:05"
    for more in (f"{path} {date}", f"{date} {path}"):
        row, = trash.read(line + more + "\n")
        assert (row["path"], row["deleted"]) == ("/home/x/a trash::deletion-date=z\nbä", "2026-12-23T09:52:05")
    assert trash.read("nonsense\nfile:///etc\t1\t(regular)\t\n") == []
