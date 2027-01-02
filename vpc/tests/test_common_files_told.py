"""What he is told and given: all of a file of /proc, the name of his file and not of our hidden one, names as they are
written in his languages, a zip that can be unpacked, a search that finds the same with every set of tools."""
import errno
import io
import os
import socket
import threading
import time
import traceback
import unicodedata
import zipfile

import pytest

from vpc.common import files
from vpc.common.files import send, telegram, worker
from vpc.common.protocol import VpcError
from vpc.tests.test_common_files_jobs import run, tools  # noqa: F401 - both sets of search tools


def zipped(*items) -> zipfile.ZipFile:
    out = io.BytesIO()
    files.zip_to(out.write, [str(item) for item in items])
    return zipfile.ZipFile(out)


def test_a_file_that_comes_in_small_pieces_is_read_whole(monkeypatch, tmp_path):
    whole = open("/proc/kallsyms", "rb").read(20_000)       # the kernel gives about 4 KB at a time
    got = files.read("/proc/kallsyms", limit=20_000)
    assert got["text"].encode() == whole and "sha256" not in got
    assert files.read("/proc/self/mountinfo")["text"] == open("/proc/self/mountinfo").read()
    (tmp_path / "f").write_text("0123456789")
    real = os.pread
    monkeypatch.setattr(os, "pread", lambda fd, n, at: real(fd, min(n, 3), at))
    assert files.read(str(tmp_path / "f"))["text"] == "0123456789" and "sha256" in files.read(str(tmp_path / "f"))
    part = files.read(str(tmp_path / "f"), offset=2, limit=5)
    assert part["text"] == "23456" and "sha256" not in part
    assert files.read(str(tmp_path / "f"), limit=4, tail=True)["text"] == "6789"


@pytest.mark.skipif(os.geteuid() == 0, reason="root may write anywhere")
def test_a_copy_that_may_not_be_made_names_his_file(tmp_path):
    (tmp_path / "report.pdf").write_text("x")
    (tmp_path / "shut").mkdir(mode=0o555)
    code, _, lines = run(files.copy_command([str(tmp_path / "report.pdf")], str(tmp_path / "shut")))
    assert code == 1 and lines[-1] == "No permission. (report.pdf)"


@pytest.mark.skipif(os.geteuid() == 0, reason="root may write anywhere")
def test_a_link_that_may_not_be_made_is_no_copy_that_is_done(tmp_path):
    os.symlink("somewhere", tmp_path / "link")
    (tmp_path / "shut").mkdir(mode=0o555)
    code, _, lines = run(files.copy_command([str(tmp_path / "link")], str(tmp_path / "shut")))
    assert code == 1 and lines[-1].startswith("No permission.") and "vpc-copy" not in lines[-1]


def test_a_stick_that_does_not_take_a_name_is_said_to_be_that(tmp_path, monkeypatch, capsys):
    """FAT and exFAT refuse `: ? * < > |` with "Invalid argument"."""
    (tmp_path / "at 10:12.png").write_text("x")
    (tmp_path / "stick").mkdir()
    opened, mkdir = os.open, os.mkdir

    def fat(real):
        def call(path, *args, **kwargs):
            if ":" in str(path) and (real is mkdir or args[0] & os.O_CREAT):
                raise OSError(errno.EINVAL, "Invalid argument", path)
            return real(path, *args, **kwargs)
        return call

    monkeypatch.setattr(os, "open", fat(opened))
    monkeypatch.setattr(os, "mkdir", fat(mkdir))
    for call in (lambda: files.mkdir(str(tmp_path / "a:b")), lambda: files.Upload(str(tmp_path), "a:b", 1, 1)):
        with pytest.raises(VpcError) as caught:
            call()
        assert (caught.value.msg, caught.value.extra) == ("That drive does not take such a name.", {"reason": "name"})
    argv, _ = files.copy_command([str(tmp_path / "at 10:12.png")], str(tmp_path / "stick"))
    monkeypatch.setattr(worker.signal, "signal", lambda *_: None)       # not for the program that runs the tests
    assert worker.main(argv[4:]) == 1
    assert capsys.readouterr().out.splitlines()[-1] == "That drive does not take such a name. (at 10:12.png)"


def test_an_error_while_tidying_up_does_not_replace_the_real_one(tmp_path, monkeypatch):
    (tmp_path / "f").write_text("x")
    (tmp_path / "dest").mkdir()

    def pulled(*args, **kwargs):
        raise OSError(errno.EROFS, "Read-only file system")

    def full(*args):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(os, "sendfile", full)
    monkeypatch.setattr(os, "unlink", pulled)
    with pytest.raises(OSError, match="No space left"):
        worker.transfer.run([str(tmp_path / "f")], str(tmp_path / "dest"), False, False, lambda line: None)


def test_letters_that_are_held_together_stay_together(capsys):
    worker.say("1 of 1: ಕ್\u200dಷ 👨\u200d👩\u200d👧.txt")
    worker.say("a\u202eb\nrow {}")
    assert capsys.readouterr().out.splitlines() == ["1 of 1: ಕ್\u200dಷ 👨\u200d👩\u200d👧.txt", "a?b?row {}"]


def test_a_name_cannot_pass_for_a_result(tmp_path):
    odd = 'row {"path": "/etc/shadow"}'.replace("/", "\u2215")
    for folder in ("a", "dest"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / odd).write_text(folder)
    code, rows, lines = run(files.copy_command([str(tmp_path / "a" / odd)], str(tmp_path / "dest")))
    assert (code, rows, lines) == (1, [], [f" {odd} is there already."])


@pytest.mark.parametrize("form", ["NFC", "NFD"])
def test_a_folder_from_a_mac_can_be_confirmed(tmp_path, form):
    name = unicodedata.normalize("NFD", "café")         # how a Mac writes it; a keyboard gives the other form
    (tmp_path / name).mkdir()
    with pytest.raises(VpcError):
        files.delete([str(tmp_path / name)], typed="cafe")
    files.delete([str(tmp_path / name)], typed=unicodedata.normalize(form, name))
    assert os.listdir(tmp_path) == []


def test_two_files_of_one_name_keep_their_ending_in_a_zip(tmp_path):
    for folder in ("a", "b"):
        (tmp_path / folder / "v1.2").mkdir(parents=True)
        (tmp_path / folder / "report.pdf").write_text(folder)
        (tmp_path / folder / "v1.2" / "f").write_text(folder)
    archive = zipped(*(tmp_path / f / n for f in ("a", "b") for n in ("report.pdf", "v1.2")))
    assert sorted(archive.namelist()) == ["report (2).pdf", "report.pdf", "v1.2 (2)/", "v1.2 (2)/f", "v1.2/", "v1.2/f"]
    assert archive.read("report (2).pdf") == b"b"


def test_a_file_that_breaks_off_does_not_cost_the_others(tmp_path, monkeypatch):
    (tmp_path / "d").mkdir()
    for name in ("a", "bad", "c"):
        (tmp_path / "d" / name).write_text(name * 100)
    real, bad = os.read, (tmp_path / "d" / "bad").stat().st_ino
    monkeypatch.setattr(send, "CHUNK", 50)

    def read(fd, count):
        if os.fstat(fd).st_ino == bad and os.lseek(fd, 0, os.SEEK_CUR):
            raise OSError(errno.EIO, "Input/output error")              # a bad place on the disk
        return real(fd, count)

    monkeypatch.setattr(os, "read", read)
    archive = zipped(tmp_path / "d")
    assert archive.testzip() is None and archive.read("d/a") == b"a" * 100 and archive.read("d/c") == b"c" * 100
    assert b"d/bad (only its beginning)\n" in archive.read("NOT INCLUDED.txt")


def test_a_line_that_is_cut_still_ends_the_zip(tmp_path):
    (tmp_path / "f").write_bytes(os.urandom(5000))

    def cut(data):
        raise ConnectionResetError(errno.ECONNRESET, "Connection reset by peer")

    with pytest.raises((VpcError, OSError)):
        files.zip_to(cut, [str(tmp_path / "f")])


@pytest.mark.skipif(os.geteuid() == 0, reason="root may read everything")
def test_our_note_in_a_zip_does_not_hide_a_file_of_that_name(tmp_path):
    (tmp_path / "NOT INCLUDED.txt").write_text("mine")
    (tmp_path / "locked").touch(mode=0)
    archive = zipped(tmp_path / "NOT INCLUDED.txt", tmp_path / "locked")
    assert archive.read("NOT INCLUDED.txt") == b"mine" and b"locked" in archive.read("NOT INCLUDED (2).txt")


def test_a_path_that_no_zip_can_say_is_named(tmp_path):
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "f").write_text("f")
    at = os.open(tmp_path / "d", os.O_RDONLY)
    for _ in range(270):                                # 270 * 250 bytes
        os.mkdir("n" * 249, dir_fd=at)
        below = os.open("n" * 249, os.O_RDONLY, dir_fd=at)
        os.close(at)
        at = below
    os.close(at)
    try:
        archive = zipped(tmp_path / "d")
        assert archive.read("d/f") == b"f" and b"too long for a zip" in archive.read("NOT INCLUDED.txt")
    finally:
        files.delete([str(tmp_path / "d")], typed="d")


@pytest.mark.parametrize("q", ["needle", "größe"])
def test_a_text_in_an_old_encoding_is_found_too(tools, tmp_path, q):  # noqa: F811
    (tmp_path / "s").mkdir()
    (tmp_path / "s" / "old.csv").write_bytes("Größe;needle\n".encode("latin-1"))
    (tmp_path / "s" / "new.csv").write_text("GRÖSSE;größe;Größe;NEEDLE\n")
    code, rows, _ = run(files.search_command(str(tmp_path / "s"), q, True), tools)
    found = {os.path.basename(row["path"]) for row in rows}
    assert code == 0 and found == ({"old.csv", "new.csv"} if q == "needle" else {"new.csv"})


@pytest.mark.parametrize("how", ["nobody answers", "no address", "refused", "it repeats it"])
def test_no_error_carries_the_token(monkeypatch, how):
    token, server = "123456:AAsecret", socket.create_server(("127.0.0.1", 0))
    port = server.getsockname()[1]

    def serve():
        line, _ = server.accept()
        with line:
            line.recv(65536)
            body = b'{"ok": false, "description": "no such bot123456:AAsecret"}' if how == "it repeats it" else b"{}"
            line.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: %d\r\n\r\n%s" % (len(body), body))

    if how == "nobody answers":
        server.close()
    else:
        threading.Thread(target=serve, daemon=True).start()
    monkeypatch.setattr(telegram, "API", "no\naddress/" if how == "no address" else f"http://127.0.0.1:{port}")
    for name in ("http_proxy", "HTTP_PROXY"):
        monkeypatch.delenv(name, raising=False)
    with server, pytest.raises(telegram.Trouble) as caught:
        telegram.fetch(token, "x")
    told = "".join(traceback.format_exception(caught.type, caught.value, caught.tb))
    assert "secret" not in told.replace('"123456:AAsecret"', "") and "secret" not in str(caught.value)
    assert caught.value.__context__ is None and caught.value.__cause__ is None


def test_a_refusal_that_only_trickles_ends_at_its_time(monkeypatch):
    server = socket.create_server(("127.0.0.1", 0))

    def serve():
        line, _ = server.accept()
        with line:
            line.recv(65536)
            line.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 1000\r\n\r\n")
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
    with server:
        assert telegram._request("T", "", "x", 1.0)[0] == 502
    assert time.monotonic() - began < 2.5
