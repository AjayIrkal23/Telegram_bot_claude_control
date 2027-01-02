"""The jobs and the line to Telegram when something is odd: a linked folder, a huge line, a tool that complains, a drive
inside what is moved, a file where a folder should go, an answer that only trickles."""
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

from vpc.common import files
from vpc.common.files import telegram, transfer, worker
from vpc.common.protocol import VpcError
from vpc.tests.test_common_files_jobs import run, tools  # noqa: F401 - both sets of search tools


def put(items, dest, move=False, overwrite=False):
    transfer.run([str(item) for item in items], str(dest), move, overwrite, lambda line: None)


@pytest.fixture
def linked(tmp_path):
    """As ~/CODE_FILES on girni: a link to the folder."""
    (tmp_path / "real" / "sub").mkdir(parents=True)
    (tmp_path / "real" / "sub" / "found.txt").write_text("needle\n" * 3)
    os.symlink(tmp_path / "real", tmp_path / "link")
    return str(tmp_path / "link")


@pytest.fixture
def other_drive(tmp_path):
    """A folder in memory: for the kernel another drive than the one of tmp_path."""
    if not os.path.isdir("/dev/shm") or os.stat("/dev/shm").st_dev == os.stat(tmp_path).st_dev:
        pytest.skip("this PC has no second drive to move to")
    with tempfile.TemporaryDirectory(dir="/dev/shm") as folder:
        yield folder


@pytest.mark.parametrize("back", [False, True], ids=["to it", "from it"])
def test_a_move_between_two_real_drives_arrives_whole(tmp_path, other_drive, back):
    src, dest = (Path(other_drive), tmp_path) if back else (tmp_path, Path(other_drive))
    (src / "d" / "sub").mkdir(parents=True)
    (src / "d" / "sub" / "f").write_text("text\n")
    transfer.run([str(src / "d")], str(dest), True, False, lambda line: None)
    assert (dest / "d" / "sub" / "f").read_text() == "text\n" and not (src / "d").exists()


@pytest.mark.parametrize("folders", [2, 999, 1000, 1500])
def test_the_size_of_the_whole_folder_is_not_lost_among_many_in_it(monkeypatch, tmp_path, folders):
    records = [(f"1\t{tmp_path}/{n}".encode(), None) for n in range(folders)] + [(f"7\t{tmp_path}".encode(), None)]
    rows: list = []
    monkeypatch.setattr(worker, "records", lambda command, with_line: iter(records))        # du: the folder last
    monkeypatch.setattr(worker, "row", rows.append)
    worker.du(str(tmp_path))
    assert {"path": str(tmp_path), "bytes": 7} in rows[:1000]               # the job keeps 1,000
    assert len(rows) == min(folders + 1, 1001)                              # one more: it says "More than 1,000"


def test_sizes_of_a_linked_folder_are_those_of_what_is_in_it(linked):
    code, rows, _ = run(files.du_command(linked))
    sizes = {row["path"]: row["bytes"] for row in rows}
    assert code == 0 and sizes[linked] > sizes[f"{linked}/sub"] > 0


@pytest.mark.parametrize("content", [False, True])
def test_a_search_in_a_linked_folder_finds_what_is_in_it(tools, linked, content):  # noqa: F811
    code, rows, _ = run(files.search_command(linked, "needle" if content else "found", content), tools)
    assert code == 0 and {row["path"] for row in rows} == {f"{linked}/sub/found.txt"}


@pytest.fixture
def says(tmp_path):
    """A tool that prints this, in small pieces."""
    def command(out: bytes = b"", err: str = "", code: int = 0) -> list[str]:
        printed = tmp_path / "printed"
        printed.write_bytes(out)
        script = ("import sys\nout = open(sys.argv[1], 'rb').read()\n"
                  "for n in range(0, len(out), 4096):\n    sys.stdout.buffer.write(out[n:n + 4096]); sys.stdout.flush()\n"
                  "sys.stderr.write(sys.argv[2])\nsys.exit(int(sys.argv[3]))")
        return [sys.executable, "-c", script, str(printed), err, str(code)]
    return command


def test_a_huge_line_is_cut_and_the_next_match_is_still_read(says):
    out = b"one\x001:needle " + b"x" * 60_000 + b"\ntwo\x002:needle\nlast\x003:" + b"y" * 9_000
    got = list(worker.records(says(out), True))
    assert [(head, line[:8]) for head, line in got] == [(b"one", b"1:needle"), (b"two", b"2:needle"),
                                                        (b"last", b"3:yyyyyy")]
    assert all(len(line) <= worker.LINE for _, line in got)


@pytest.mark.parametrize("note", ['WARNING: stopped searching binary file after match (found "\\0" byte around offset 9)',
                                  'binary file matches (found "\\0" byte around offset 9)'])
def test_what_rg_says_about_a_binary_file_does_not_swallow_the_next_match(says, note):
    out = f"a\x001:needle\na: {note}\nb\x002:needle\n".encode()
    assert list(worker.records(says(out), True)) == [(b"a", b"1:needle"), (b"b", b"2:needle")]


def test_a_tool_that_failed_and_found_nothing_is_not_an_empty_result(says):
    with pytest.raises(VpcError, match="Transport endpoint"):
        list(worker.records(says(err="du: x: Transport endpoint is not connected\n", code=1), False))
    assert list(worker.records(says(code=1), False)) == []                       # grep: nothing found
    assert list(worker.records(says(err="x: Permission denied\n", code=1), False)) == []


@pytest.mark.parametrize("content", [False, True])
@pytest.mark.parametrize("has", [("fd", "rg"), ("fdfind", "rg"), ()])
def test_a_search_of_the_whole_disk_leaves_out_what_is_no_disk(monkeypatch, content, has):
    monkeypatch.setattr(os, "listdir", lambda path: ["bin", "dev", "etc", "home", "proc", "run", "sys", "usr"])
    monkeypatch.setattr(os.path, "islink", lambda path: path == "/bin")
    monkeypatch.setattr(worker, "tool", lambda name: name if name in has else None)
    argv = worker.search_tool("/", "q", content)
    paths = [a.removeprefix("--exclude=") for a in argv if a.removeprefix("--exclude=").startswith("/")]
    if content:                                         # grep on /proc/kmsg would wait for ever
        assert paths == ["/etc", "/home", "/usr"]
    else:                                               # by name: /etc itself must still be found
        assert sorted(paths) == ["/", "/dev", "/proc", "/run", "/sys"]
        assert not has or argv[0] == has[0]             # Ubuntu calls it fdfind


def test_nothing_is_copied_off_a_drive_before_a_mount_inside_is_refused(tmp_path, monkeypatch):
    (tmp_path / "src" / "d" / "a").mkdir(parents=True)
    (tmp_path / "src" / "d" / "a" / "f").write_text("f")
    (tmp_path / "src" / "d" / "drive").mkdir()
    (tmp_path / "dest").mkdir()
    real, looked = transfer.noreplace, os.stat

    def other_drive(src_fd, name, dst_fd, new_name):
        if src_fd != dst_fd:
            raise OSError(18, "Invalid cross-device link")
        real(src_fd, name, dst_fd, new_name)

    def mounted(path, *args, **kwargs):
        found = looked(path, *args, **kwargs)
        if path == "drive":
            return os.stat_result((found.st_mode, found.st_ino, found.st_dev + 1, *found[3:10]))
        return found

    monkeypatch.setattr(transfer, "noreplace", other_drive)
    monkeypatch.setattr(os, "stat", mounted)
    with pytest.raises(VpcError, match="mounted inside"):
        put([tmp_path / "src" / "d"], tmp_path / "dest", move=True)
    monkeypatch.undo()
    assert os.listdir(tmp_path / "dest") == [] and (tmp_path / "src" / "d" / "a" / "f").exists()


@pytest.mark.parametrize("fails", [False, True])
def test_the_original_goes_only_when_the_copy_is_on_the_other_drive(tmp_path, monkeypatch, fails):
    (tmp_path / "f").write_text("f")
    (tmp_path / "dest").mkdir()
    real, seen = transfer.noreplace, []

    def other_drive(src_fd, name, dst_fd, new_name):
        if src_fd != dst_fd:
            raise OSError(18, "Invalid cross-device link")
        real(src_fd, name, dst_fd, new_name)

    def sync(fd):
        seen.append((tmp_path / "f").exists())
        if fails:
            raise OSError(5, "Input/output error")              # a stick that was pulled

    monkeypatch.setattr(transfer, "noreplace", other_drive)
    monkeypatch.setattr(transfer, "sync_disk", sync)
    if fails:
        with pytest.raises(OSError):
            put([tmp_path / "f"], tmp_path / "dest", move=True)
    else:
        put([tmp_path / "f"], tmp_path / "dest", move=True)
    assert seen == [True] and (tmp_path / "f").exists() is fails


@pytest.mark.parametrize("move", [False, True])
@pytest.mark.parametrize("source,there", [("d/", "d"), ("d", "d/"), ("top/d/", "top/d"), ("top/d", "top/d/")])
def test_a_file_and_a_folder_of_one_name_are_said_to_be_that(tmp_path, move, source, there):
    for base, path in ((tmp_path / "src", source), (tmp_path / "dest", there)):
        if path.endswith("/"):
            (base / path).mkdir(parents=True)
        else:
            (base / path).parent.mkdir(parents=True, exist_ok=True)
            (base / path).write_text(base.name)
    with pytest.raises(VpcError, match="only one of the two is a folder") as caught:
        put([tmp_path / "src" / source.split("/")[0]], tmp_path / "dest", move=move, overwrite=True)
    assert caught.value.extra == {"reason": "exists"}
    assert (tmp_path / "dest" / there.rstrip("/")).is_dir() == there.endswith("/")
    assert (tmp_path / "src" / source.rstrip("/")).exists()


def test_an_answer_that_only_trickles_ends_at_its_time(monkeypatch):
    server = socket.create_server(("127.0.0.1", 0))

    def serve():
        line, _ = server.accept()
        with line:
            line.recv(65536)
            line.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\n")
            try:
                for _ in range(40):
                    line.sendall(b"x")
                    time.sleep(0.1)
            except OSError:
                pass

    threading.Thread(target=serve, daemon=True).start()
    monkeypatch.setattr(telegram, "API", f"http://127.0.0.1:{server.getsockname()[1]}")
    for name in ("http_proxy", "HTTP_PROXY"):
        monkeypatch.delenv(name, raising=False)
    began = time.monotonic()
    with server, pytest.raises(telegram.Trouble, match="too slow"):
        telegram._request("T", "", "x", 1.0)
    assert time.monotonic() - began < 2.5


@pytest.mark.parametrize("what, said", [
    (TimeoutError("timed out"), "Telegram did not answer in time."),
    (ConnectionRefusedError(111, "refused"), "The line to Telegram broke."),
])
def test_a_line_that_breaks_is_said_in_words_and_the_class_goes_to_the_journal(monkeypatch, caplog, what, said):
    def broken(*_, **__):
        raise what
    monkeypatch.setattr(telegram.urllib.request, "urlopen", broken)
    with pytest.raises(telegram.Trouble) as caught:
        telegram._request("SECRET-TOKEN", "", "sendMessage", 1.0)
    assert str(caught.value) == said and caught.value.__context__ is None
    assert type(what).__name__ in caplog.text and "SECRET-TOKEN" not in caplog.text
