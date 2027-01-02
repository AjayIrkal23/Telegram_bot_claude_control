"""Somebody goes on working while files are copied, moved, deleted or uploaded: nothing that he wrote is lost, and what
is cancelled leaves nothing behind."""
import errno
import os
import signal
import subprocess
import sys

import pytest

from vpc.common import files
from vpc.common.files import single, transfer
from vpc.common.protocol import VpcError


def failure(call, *args, **kwargs) -> VpcError:
    with pytest.raises(VpcError) as caught:
        call(*args, **kwargs)
    return caught.value


def move(item, dest, overwrite=False) -> None:
    transfer.run([str(item)], str(dest), True, overwrite, lambda line: None)


@pytest.fixture
def recording(tmp_path):
    (tmp_path / "rec" / "day").mkdir(parents=True)
    (tmp_path / "rec" / "day" / "one.mp4").write_text("1111")
    (tmp_path / "rec" / "day" / "log").write_text("line 1\n")
    (tmp_path / "dest").mkdir()
    return tmp_path


@pytest.fixture
def other_drive(monkeypatch):
    """From one folder to another, as if the other were on another drive."""
    real = transfer.noreplace

    def rename(src_fd, name, dst_fd, new_name):
        if src_fd != dst_fd:
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        real(src_fd, name, dst_fd, new_name)

    monkeypatch.setattr(transfer, "noreplace", rename)


@pytest.mark.parametrize("late", ["a new file", "more in a file", "a file replaced by one as long"])
def test_what_is_written_during_a_move_to_another_drive_is_not_deleted(recording, other_drive, monkeypatch, late):
    day = recording / "rec" / "day"
    before = {name: (day / name).read_text() for name in ("one.mp4", "log")}

    def meanwhile(fd):                      # everything has been copied, nothing is removed yet
        if late == "a new file":
            (day / "two.mp4").write_text("2222")
        elif late == "more in a file":
            with open(day / "log", "a") as log:
                log.write("line 2\n")
        else:
            (day / "new").write_text("9999")
            os.replace(day / "new", day / "one.mp4")

    monkeypatch.setattr(transfer, "sync_disk", meanwhile)
    error = failure(move, recording / "rec", recording / "dest")
    wrong = {"a new file": "two.mp4", "more in a file": "log"}.get(late, "one.mp4")
    assert error.code == "busy" and error.msg == \
        f"Not moved: {wrong} was written while it was copied. The original is untouched."
    now = before | {"a new file": {"two.mp4": "2222"}, "more in a file": {"log": "line 1\nline 2\n"}}.get(
        late, {"one.mp4": "9999"})
    assert {path.name: path.read_text() for path in day.iterdir()} == now
    assert (recording / "dest" / "rec" / "day" / "log").read_text() == "line 1\n"


@pytest.mark.parametrize("new", [True, False], ids=["a new file", "more in the one that goes next"])
def test_what_is_written_while_the_original_goes_stays_too(recording, other_drive, monkeypatch, new):
    day, unlink, late = recording / "rec" / "day", os.unlink, {}

    def meanwhile(path, *args, **kwargs):
        if path in ("log", "one.mp4") and not late:         # the first of the two goes
            name = "two.mp4" if new else {"log": "one.mp4", "one.mp4": "log"}[path]
            with open(day / name, "a") as file:
                file.write("written late")
            late[name] = (day / name).read_text()
        unlink(path, *args, **kwargs)

    monkeypatch.setattr(os, "unlink", meanwhile)
    error = failure(move, recording / "rec", recording / "dest")
    assert error.code == "busy" and "while it was moved" in error.msg
    assert {path.name: path.read_text() for path in day.iterdir()} == late


def test_a_quiet_folder_with_links_still_moves(recording, other_drive):
    os.symlink("one.mp4", recording / "rec" / "day" / "link")
    os.link(recording / "rec" / "day" / "log", recording / "rec" / "twin")
    move(recording / "rec", recording / "dest")
    assert not (recording / "rec").exists()
    assert os.readlink(recording / "dest" / "rec" / "day" / "link") == "one.mp4"
    assert (recording / "dest" / "rec" / "twin").read_text() == "line 1\n"


def test_a_folder_that_is_filled_while_it_is_merged_says_so(recording, monkeypatch):
    (recording / "dest" / "rec").mkdir()
    rmdir = os.rmdir

    def filled(path, *args, **kwargs):
        if path == "rec":
            (recording / "rec" / "new").write_text("n")
        rmdir(path, *args, **kwargs)

    monkeypatch.setattr(os, "rmdir", filled)
    error = failure(move, recording / "rec", recording / "dest", overwrite=True)
    assert error.code == "busy" and error.msg == "Something new appeared in it while it was moved; try again."
    assert (recording / "rec" / "new").exists()


def test_two_names_of_one_file_become_one_when_one_is_moved_over_the_other(recording):
    os.link(recording / "rec" / "day" / "log", recording / "dest" / "log")
    # rename() does nothing then, and says that it did
    move(recording / "rec" / "day" / "log", recording / "dest", overwrite=True)
    assert not (recording / "rec" / "day" / "log").exists() and (recording / "dest" / "log").read_text() == "line 1\n"


@pytest.mark.parametrize("how", ["copy", "upload"])
def test_a_file_that_appears_at_the_last_moment_is_not_replaced(tmp_path, monkeypatch, how):
    (tmp_path / "f").write_text("new")
    (tmp_path / "dest").mkdir()
    real = os.fsync

    def meanwhile(fd):                      # all is written and was looked at; only the name is missing
        (tmp_path / "dest" / "f").write_text("theirs")
        real(fd)

    if how == "copy":
        monkeypatch.setattr(os, "fsync", meanwhile)
        with pytest.raises(FileExistsError):
            transfer.run([str(tmp_path / "f")], str(tmp_path / "dest"), False, False, lambda line: None)
        assert os.listdir(tmp_path / "dest") == ["f"]
    else:
        up = files.Upload(str(tmp_path / "dest"), "f", 3, 1)
        up.write(b"new")
        monkeypatch.setattr(os, "fsync", meanwhile)
        assert failure(up.finish).extra == {"reason": "exists"}
    assert (tmp_path / "dest" / "f").read_text() == "theirs"


@pytest.mark.parametrize("takes,at", [([1.0] * 4, [1000, 2000, 3000, 4000]), ([0.0] * 2, [1000, 3000]),
                                      ([0.0, 1.0, 1.0], [1000, 3000, 4000])], ids=["stick", "quick drive", "slower"])
def test_a_large_file_is_flushed_in_steps(tmp_path, monkeypatch, takes, at):
    """The agent gives a cancelled job 2 s. A flush cannot be interrupted, and one of all that a drive has not taken yet
    lasts minutes on a stick: the job was killed in it and left the hidden half as large as the file."""
    monkeypatch.setattr(single, "STEP", 1000)
    (tmp_path / "film").write_bytes(os.urandom(4500))
    (tmp_path / "dest").mkdir()
    flushed, now = [], [0.0]

    def flush(fd):
        flushed.append(os.fstat(fd).st_size)
        now[0] += takes[len(flushed) - 1]

    monkeypatch.setattr(os, "fdatasync", flush)
    monkeypatch.setattr(single.time, "monotonic", lambda: now[0])
    transfer.run([str(tmp_path / "film")], str(tmp_path / "dest"), False, False, lambda line: None)
    monkeypatch.undo()
    assert flushed == at and (tmp_path / "dest" / "film").read_bytes() == (tmp_path / "film").read_bytes()


def test_a_flush_that_fails_in_the_middle_leaves_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(single, "STEP", 1000)
    (tmp_path / "film").write_bytes(b"x" * 4500)
    (tmp_path / "dest").mkdir()

    def broken(fd):
        raise OSError(errno.EIO, "Input/output error")

    monkeypatch.setattr(os, "fdatasync", broken)
    with pytest.raises(OSError, match="Input/output"):
        transfer.run([str(tmp_path / "film")], str(tmp_path / "dest"), False, False, print)
    assert os.listdir(tmp_path / "dest") == []


def test_a_cancelled_copy_leaves_nothing(tmp_path):
    (tmp_path / "film").write_bytes(b"x" * 3000)
    (tmp_path / "dest").mkdir()
    argv, _ = files.copy_command([str(tmp_path / "film")], str(tmp_path / "dest"))
    # the real worker, with a flush in which the signal comes
    slow = ("import os, runpy, signal, sys\nfrom vpc.common.files import single\nsingle.STEP = 1000\n"
            "os.fdatasync = lambda fd: os.kill(os.getpid(), signal.SIGTERM)\n"
            "sys.argv = sys.argv[1:]\nrunpy.run_path(sys.argv[0], run_name='__main__')")
    done = subprocess.run([sys.executable, "-B", "-c", slow, *argv[3:]], capture_output=True, timeout=30,
                          env={**os.environ, "PYTHONPATH": str(files.jobs.WORKER.parents[3])})
    assert done.returncode == 128 + signal.SIGTERM, done.stderr
    assert os.listdir(tmp_path / "dest") == []


def test_deleting_goes_on_past_what_is_gone_already(tmp_path):
    # a second tap, or the same request again after the line broke
    items = [str(tmp_path / name) for name in ("a", "b", "c")]
    for item in items:
        open(item, "w").close()
    os.unlink(items[1])
    assert files.delete(items) == {"done": 2}
    assert os.listdir(tmp_path) == []
    assert failure(files.delete, items).extra == {"reason": "gone"}         # nothing of it was there


def test_a_flush_that_failed_is_not_followed_by_saved(tmp_path, monkeypatch):
    up = files.Upload(str(tmp_path), "film", 3, 1)
    up.write(b"abc")
    real = os.fsync

    def once(fd):                           # Linux tells such an error once; the next flush says that all is well
        monkeypatch.setattr(os, "fsync", real)
        raise OSError(errno.EIO, "Input/output error")

    monkeypatch.setattr(os, "fsync", once)
    assert failure(up.finish).msg == "Input/output error"
    again = files.Upload(str(tmp_path), "film", 3, 1)
    assert again.offset == 0
    again.close()


def test_a_disk_without_locks_takes_uploads(tmp_path, monkeypatch):
    def none(fd, how):
        raise OSError(errno.ENOLCK, "No locks available")

    monkeypatch.setattr(files.upload.fcntl, "flock", none)
    old = files.Upload(str(tmp_path), "f", 9, 1)
    old.write(b"old")
    old.close()
    up = files.Upload(str(tmp_path), "f", 3, 1)
    up.write(b"abc")
    assert up.finish() == {"saved": str(tmp_path / "f")} and os.listdir(tmp_path) == ["f"]
