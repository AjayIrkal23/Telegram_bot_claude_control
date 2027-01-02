"""Browsing, saving, deleting and uploading when something is odd: a device, a mount that is closed to us, a file set to
read only, a tree that changes under the walk, a second upload, a disk that cannot take the file."""
import errno
import hashlib
import io
import os
import stat
import zipfile
from contextlib import contextmanager

import pytest

from vpc.common import files
from vpc.common.files import paths, upload
from vpc.common.protocol import VpcError


def failure(call, *args, **kwargs) -> VpcError:
    with pytest.raises(VpcError) as caught:
        call(*args, **kwargs)
    return caught.value


def test_reading_opens_nothing_but_a_normal_file(tmp_path, monkeypatch):
    os.mkfifo(tmp_path / "pipe")
    opened, real = [], os.open
    monkeypatch.setattr(os, "open", lambda path, *a, **k: opened.append(path) or real(path, *a, **k))
    # opening a device can act on it: /dev/watchdog restarts the PC when it is closed again
    for path in ("/dev/zero", str(tmp_path / "pipe")):
        assert failure(files.read, path).code == "refused"
    assert opened == []


class Closed:
    """An entry that cannot be looked at: the mount of another user (to root), or a dead one."""

    def __init__(self, entry):
        self.entry, self.name = entry, entry.name

    def stat(self, follow_symlinks=True):
        raise OSError(errno.ENOTCONN, "Transport endpoint is not connected")

    def is_dir(self, follow_symlinks=True):
        return self.entry.is_dir(follow_symlinks=follow_symlinks)

    def is_symlink(self):
        return self.entry.is_symlink()


def test_one_dead_mount_does_not_hide_the_whole_folder(tmp_path, monkeypatch):
    (tmp_path / "mount").mkdir()
    (tmp_path / "f").write_text("f")
    real = os.scandir

    @contextmanager
    def scandir(path):
        with real(path) as entries:
            yield [Closed(e) if e.name == "mount" else e for e in entries]

    monkeypatch.setattr(os, "scandir", scandir)
    rows = {e["name"]: e for e in files.list(str(tmp_path))["entries"]}
    monkeypatch.undo()
    assert rows["mount"] == {"name": "mount", "type": "dir", "size": 0, "mtime": 0, "mode": "0000", "owner": ""}
    assert rows["f"]["size"] == 1


@pytest.mark.skipif(os.geteuid() == 0, reason="root may look anywhere")
def test_a_folder_that_may_not_be_entered_still_says_so(tmp_path):
    (tmp_path / "shut").mkdir()
    (tmp_path / "shut" / "f").touch()
    (tmp_path / "shut").chmod(0o600)
    try:
        assert failure(files.list, str(tmp_path / "shut")).extra == {"reason": "permission"}
    finally:
        (tmp_path / "shut").chmod(0o700)


@pytest.mark.skipif(os.geteuid() == 0, reason="root may write anything")
def test_a_file_set_to_read_only_is_not_written_over(tmp_path):
    (tmp_path / "f").write_text("old")
    (tmp_path / "f").chmod(0o444)
    error = failure(files.write, str(tmp_path / "f"), "new", hashlib.sha256(b"old").hexdigest())
    assert (error.code, error.extra) == ("refused", {"reason": "permission"}) and "read only" in error.msg
    assert (tmp_path / "f").read_text() == "old" and os.listdir(tmp_path) == ["f"]


def test_saving_over_a_folder_says_what_it_is(tmp_path):
    (tmp_path / "d").mkdir()
    assert failure(files.write, str(tmp_path / "d"), "x", "0" * 64).msg == "That is not a normal file."


def synced_folders(monkeypatch, broken: bool = False) -> list:
    """For each fsync: was it a folder."""
    seen, real = [], os.fsync

    def sync(fd):
        seen.append(stat.S_ISDIR(os.fstat(fd).st_mode))
        if broken and seen[-1]:
            raise OSError(errno.EINVAL, "Invalid argument")     # a file system that cannot
        real(fd)

    monkeypatch.setattr(os, "fsync", sync)
    return seen


@pytest.mark.parametrize("broken", [False, True])
def test_saved_means_the_name_is_on_the_disk_too(tmp_path, monkeypatch, broken):
    seen = synced_folders(monkeypatch, broken)
    files.write(str(tmp_path / "new"), "a", "")
    files.write(str(tmp_path / "new"), "b", hashlib.sha256(b"a").hexdigest())
    up = files.Upload(str(tmp_path), "up", 1, 1)
    up.write(b"x")
    assert up.finish() == {"saved": str(tmp_path / "up")}
    assert seen == [False, True] * 3 and (tmp_path / "new").read_text() == "b"


def test_a_save_that_could_not_be_put_on_the_disk_says_why(tmp_path, monkeypatch):
    real = os.fsync

    def sync(fd):
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            raise OSError(errno.EIO, "Input/output error")
        real(fd)

    monkeypatch.setattr(os, "fsync", sync)
    error = failure(files.write, str(tmp_path / "new"), "a", "")
    assert error.extra.get("reason") != "gone" and "Input/output" in error.msg     # not the tidying up's own error


@pytest.mark.parametrize("who", ["4294967295", "4294967296", "99999999999999999999"])
def test_a_user_number_that_is_none(tmp_path, who):
    (tmp_path / "f").touch()                        # 4294967295 is -1 to the kernel: "leave it", said as done
    assert failure(files.chown, [str(tmp_path / "f")], who, str(os.getgid())).code == "bad_args"
    assert failure(files.chown, [str(tmp_path / "f")], str(os.getuid()), who).code == "bad_args"


def test_what_vanishes_while_it_is_deleted_is_simply_gone(tmp_path, monkeypatch):
    (tmp_path / "d").mkdir()
    for name in ("before-the-look", "before-the-unlink", "stays"):
        (tmp_path / "d" / name).touch()
    looked, unlink = os.stat, os.unlink

    def stat_late(path, *args, **kwargs):
        if path == "before-the-look":
            unlink(tmp_path / "d" / path)
        return looked(path, *args, **kwargs)

    def unlink_late(path, *args, **kwargs):
        if path == "before-the-unlink":
            unlink(path, *args, **kwargs)
        unlink(path, *args, **kwargs)

    monkeypatch.setattr(os, "stat", stat_late)
    monkeypatch.setattr(os, "unlink", unlink_late)
    files.delete([str(tmp_path / "d")], typed="d")
    monkeypatch.undo()
    assert os.listdir(tmp_path) == []


def test_a_folder_that_is_filled_while_it_is_deleted_says_so(tmp_path, monkeypatch):
    (tmp_path / "d" / "log").mkdir(parents=True)
    rmdir = os.rmdir

    def filled(path, *args, **kwargs):
        if path == "log":
            (tmp_path / "d" / "log" / "new-line").touch()
        rmdir(path, *args, **kwargs)

    monkeypatch.setattr(os, "rmdir", filled)
    error = failure(files.delete, [str(tmp_path / "d")], typed="d")
    assert error.code == "busy" and "while it was deleted" in error.msg


def test_an_empty_folder_without_the_x_right_is_given_it_back(tmp_path):
    (tmp_path / "d" / "shut").mkdir(parents=True)
    (tmp_path / "d" / "shut").chmod(0o600)
    files.chmod([str(tmp_path / "d")], "755", recursive=True, typed="d")
    assert stat.S_IMODE((tmp_path / "d" / "shut").stat().st_mode) == 0o755


def test_one_attribute_that_cannot_be_set_does_not_cost_the_others(tmp_path, monkeypatch):
    (tmp_path / "f").touch()
    given = []

    def setxattr(fd, name, value):
        if name == "security.capability":
            raise PermissionError(errno.EPERM, "only root")
        given.append(name)

    monkeypatch.setattr(os, "listxattr", lambda fd: ["security.capability", "user.note"])
    monkeypatch.setattr(os, "getxattr", lambda fd, name: b"v")
    monkeypatch.setattr(os, "setxattr", setxattr)
    with open(tmp_path / "f") as file:
        paths.like(file.fileno(), file.fileno(), os.fstat(file.fileno()))
    assert given == ["user.note"]


def test_a_second_file_of_the_same_name_leaves_one_that_is_arriving(tmp_path):
    first = files.Upload(str(tmp_path), "f", 6, 1)
    first.write(b"abc")
    second = files.Upload(str(tmp_path), "f", 9, 2)     # another device sends another f at the same time
    first.write(b"def")
    assert first.finish() == {"saved": str(tmp_path / "f")}
    second.write(b"123456789")
    assert failure(second.finish).extra == {"reason": "exists"}
    assert (tmp_path / "f").read_bytes() == b"abcdef"


def test_a_part_that_got_its_name_between_opening_and_locking(tmp_path, monkeypatch):
    real = upload.fcntl.flock

    def late(fd, how):
        for name in os.listdir(tmp_path):
            os.rename(tmp_path / name, tmp_path / "f")     # the other upload of it has just finished
        real(fd, how)

    monkeypatch.setattr(upload.fcntl, "flock", late)
    assert failure(files.Upload, str(tmp_path), "f", 3, 1).code == "busy"


def test_a_disk_that_cannot_hold_so_large_a_file_keeps_no_part(tmp_path, monkeypatch):
    up = files.Upload(str(tmp_path), "film", 3, 1)

    def too_large(*args):
        raise OSError(errno.EFBIG, "File too large")            # FAT and more than 4 GB

    monkeypatch.setattr(os, "pwrite", too_large)
    assert failure(up.write, b"abc").msg == "The file is too large for that disk."
    assert os.listdir(tmp_path) == []


def test_two_names_that_read_the_same_are_both_in_the_zip(tmp_path):
    (tmp_path / "d").mkdir()
    for raw, text in ((b"a\xff.txt", "one"), (b"a\xfe.txt", "two")):
        with open(os.fsencode(tmp_path / "d") + b"/" + raw, "w") as file:
            file.write(text)
    out = io.BytesIO()
    files.zip_to(out.write, [str(tmp_path / "d")])
    archive = zipfile.ZipFile(out)
    inside = [name for name in archive.namelist() if name != "d/"]
    assert len(set(inside)) == 2 and sorted(archive.read(name) for name in inside) == [b"one", b"two"]


def test_a_download_does_not_follow_a_link_that_was_put_there(tmp_path):
    (tmp_path / "secret").write_text("s")
    os.symlink(tmp_path / "secret", tmp_path / "f")     # its callers hand over a resolved path
    sent = []
    assert failure(files.file_to, sent.append, str(tmp_path / "f"), 1).extra == {"reason": "link"}
    assert sent == []
