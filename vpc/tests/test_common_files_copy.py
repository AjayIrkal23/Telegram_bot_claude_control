"""What copy and move must never do: lose what was there, follow a swapped folder, or leave half a file."""
import os
import shutil

import pytest

from vpc.common.files import transfer
from vpc.common.protocol import VpcError


def put(items, dest, move=False, overwrite=False, say=print):
    transfer.run([str(item) for item in items], str(dest), move, overwrite, say)


def test_onto_a_disk_without_modes_and_links_the_files_still_arrive(tmp_path, monkeypatch):
    # a USB stick with FAT: chmod and symlink answer "not permitted"
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "f").write_text("f")
    os.symlink("f", tmp_path / "src" / "link")
    (tmp_path / "dest").mkdir()

    def not_here(*args, **kwargs):
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(os, "fchmod", not_here)
    monkeypatch.setattr(os, "symlink", not_here)
    lines = []
    put([tmp_path / "src"], tmp_path / "dest", say=lines.append)
    assert os.listdir(tmp_path / "dest" / "src") == ["f"]
    assert any(line.startswith("Left out") and "link" in line for line in lines)


def test_a_copy_hands_every_entry_to_the_owner_of_the_original(tmp_path, monkeypatch):
    # what vpc-root does for a user's folder; only the calls can be seen without root
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "f").touch()
    os.symlink("f", tmp_path / "src" / "link")
    (tmp_path / "dest").mkdir()
    given = []
    monkeypatch.setattr(os, "fchown", lambda fd, uid, gid: given.append((os.fstat(fd).st_mode & 0o170000, uid, gid)))
    monkeypatch.setattr(os, "chown", lambda name, uid, gid, **k: given.append(("link", uid, gid, k["follow_symlinks"])))
    put([tmp_path / "src"], tmp_path / "dest")
    mine = (os.getuid(), os.getgid())
    assert sorted(given, key=str) == sorted([(0o100000, *mine), (0o040000, *mine), ("link", *mine, False)], key=str)


@pytest.mark.parametrize("move", [False, True])
def test_two_items_of_one_name_never_land_on_each_other(tmp_path, move):
    for folder in ("a", "b", "dest"):
        (tmp_path / folder).mkdir()
    (tmp_path / "a" / "f").write_text("first")
    (tmp_path / "b" / "f").write_text("second")
    with pytest.raises(VpcError):
        put([tmp_path / "a" / "f", tmp_path / "b" / "f"], tmp_path / "dest", move=move, overwrite=True)
    assert (tmp_path / "a" / "f").read_text() == "first" and (tmp_path / "b" / "f").read_text() == "second"


def test_nothing_is_put_over_the_folder_it_lies_in(tmp_path):
    (tmp_path / "x" / "x").mkdir(parents=True)
    (tmp_path / "x" / "x" / "x").write_text("deep")
    with pytest.raises(VpcError):
        put([tmp_path / "x" / "x"], tmp_path, move=True, overwrite=True)
    assert (tmp_path / "x" / "x" / "x").read_text() == "deep"


def test_the_copy_of_a_file_that_grows_ends_at_the_size_it_had(tmp_path, monkeypatch):
    log = tmp_path / "log"
    log.write_bytes(b"x" * 100)
    (tmp_path / "dest").mkdir()
    sent = os.sendfile

    def growing(out, source, offset, count):
        with open(log, "ab") as more:
            more.write(b"y" * 1000)
        return sent(out, source, offset, min(count, 30))

    monkeypatch.setattr(os, "sendfile", growing)
    put([log], tmp_path / "dest")
    assert (tmp_path / "dest" / "log").read_bytes() == b"x" * 100


@pytest.mark.parametrize("cut", [OSError(28, "No space left on device"), KeyboardInterrupt()])
def test_a_copy_that_is_cut_leaves_the_old_file_whole(tmp_path, monkeypatch, cut):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "f").write_text("new" * 100_000)
    (tmp_path / "dest").mkdir()
    (tmp_path / "dest" / "f").write_text("old")

    def stop(*args, **kwargs):
        raise cut

    monkeypatch.setattr(os, "sendfile", stop)
    with pytest.raises(type(cut)):
        put([tmp_path / "src" / "f"], tmp_path / "dest", overwrite=True)
    assert (tmp_path / "dest" / "f").read_text() == "old" and os.listdir(tmp_path / "dest") == ["f"]


@pytest.mark.parametrize("moment", ["before it is looked at", "between the look and the opening"])
def test_a_folder_swapped_for_a_link_while_a_copy_runs(tmp_path, monkeypatch, moment):
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "secret").write_text("s")
    (tmp_path / "src" / "sub").mkdir(parents=True)
    (tmp_path / "src" / "a").write_text("a")
    (tmp_path / "dest").mkdir()
    listed, opened = os.listdir, os.open

    def swap():
        if not os.path.islink(tmp_path / "src" / "sub"):
            os.rmdir(tmp_path / "src" / "sub")
            os.symlink(tmp_path / "outside", tmp_path / "src" / "sub")

    monkeypatch.setattr(os, "listdir", lambda fd: sorted(listed(fd)))
    if moment == "before it is looked at":
        monkeypatch.setattr(os, "sendfile", lambda *a, sent=os.sendfile: swap() or sent(*a))
    else:
        monkeypatch.setattr(os, "open", lambda path, *a, **k: (path == "sub" and swap()) or opened(path, *a, **k))
    try:
        put([tmp_path / "src"], tmp_path / "dest")
    except (OSError, VpcError):
        pass
    monkeypatch.undo()
    copied = tmp_path / "dest" / "src" / "sub"
    assert copied.is_symlink() or not (copied / "secret").exists()


def test_a_move_to_another_drive_removes_the_original_only_when_all_arrived(tmp_path, monkeypatch):
    (tmp_path / "src" / "d").mkdir(parents=True)
    (tmp_path / "src" / "d" / "f").write_text("f")
    os.mkfifo(tmp_path / "src" / "d" / "pipe")
    (tmp_path / "dest").mkdir()
    real = transfer.noreplace

    def rename(src_fd, name, dst_fd, new_name):
        if src_fd != dst_fd:            # from one folder to the other: as if that were another drive
            raise OSError(18, "Invalid cross-device link")
        real(src_fd, name, dst_fd, new_name)

    monkeypatch.setattr(transfer, "noreplace", rename)
    with pytest.raises(VpcError):
        put([tmp_path / "src" / "d"], tmp_path / "dest", move=True)
    assert (tmp_path / "src" / "d" / "f").exists() and (tmp_path / "src" / "d" / "pipe").exists()
    os.unlink(tmp_path / "src" / "d" / "pipe")
    shutil.rmtree(tmp_path / "dest" / "d")
    put([tmp_path / "src" / "d"], tmp_path / "dest", move=True)
    assert not (tmp_path / "src" / "d").exists() and (tmp_path / "dest" / "d" / "f").read_text() == "f"
