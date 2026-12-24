"""Uploads and downloads (contracts 15)."""
import hashlib
import io
import os
import stat
import zipfile

import pytest

from vpc.common import files
from vpc.common.protocol import VpcError

DATA = os.urandom(300_000)


def send(folder, name="big.bin", data=DATA, mtime=1000, overwrite=False, start=None, stop=None):
    upload = files.Upload(str(folder), name, len(data), mtime, overwrite)
    upload.write(data[upload.offset if start is None else start:stop])
    return upload.finish()


def test_a_cut_upload_goes_on_where_it_was(tmp_path):
    assert send(tmp_path, stop=100_000) == {"offset": 100_000}
    assert [n for n in os.listdir(tmp_path)] == [".big.bin.300000-1000.vpc-part"]
    again = files.Upload(str(tmp_path), "big.bin", len(DATA), 1000, False)
    assert again.offset == 100_000
    again.write(DATA[again.offset:])
    assert again.finish() == {"saved": str(tmp_path / "big.bin")}
    assert hashlib.sha256((tmp_path / "big.bin").read_bytes()).digest() == hashlib.sha256(DATA).digest()
    assert os.listdir(tmp_path) == ["big.bin"]


@pytest.mark.parametrize("size,mtime", [(len(DATA) + 1, 1000), (len(DATA), 1001)])
def test_another_file_of_the_same_name_starts_at_0(tmp_path, size, mtime):
    send(tmp_path, stop=100_000)
    other = files.Upload(str(tmp_path), "big.bin", size, mtime, False)
    assert other.offset == 0 and len(os.listdir(tmp_path)) == 1
    new = os.urandom(size)
    other.write(new)
    assert other.finish() == {"saved": str(tmp_path / "big.bin")}
    assert (tmp_path / "big.bin").read_bytes() == new and os.listdir(tmp_path) == ["big.bin"]


def test_it_never_overwrites_unless_asked_and_keeps_the_mode(tmp_path):
    (tmp_path / "f").write_text("old")
    (tmp_path / "f").chmod(0o700)
    with pytest.raises(VpcError) as caught:
        send(tmp_path, "f", b"new")
    assert caught.value.extra == {"reason": "exists"} and (tmp_path / "f").read_text() == "old"
    assert send(tmp_path, "f", b"new", overwrite=True) == {"saved": str(tmp_path / "f")}
    assert (tmp_path / "f").read_text() == "new" and stat.S_IMODE((tmp_path / "f").stat().st_mode) == 0o700


def test_a_file_that_appears_during_the_upload_is_not_replaced(tmp_path):
    upload = files.Upload(str(tmp_path), "f", 3, 1, False)
    upload.write(b"new")
    (tmp_path / "f").write_text("meanwhile")
    with pytest.raises(VpcError):
        upload.finish()
    assert (tmp_path / "f").read_text() == "meanwhile"


@pytest.mark.parametrize("name", ["../x", "/etc/x", "", ".", "..", "a\x00b", "a\nb", "n" * 256])
def test_bad_names(tmp_path, name):
    with pytest.raises(VpcError) as caught:
        files.Upload(str(tmp_path), name, 1, 1, True)
    assert caught.value.code == "bad_args" and os.listdir(tmp_path) == []


def test_a_link_as_target_is_refused_and_a_link_as_part_is_not_written_through(tmp_path):
    (tmp_path / "victim").write_text("v")
    os.symlink(tmp_path / "victim", tmp_path / "link")
    with pytest.raises(VpcError):
        files.Upload(str(tmp_path), "link", 3, 1, True)
    os.symlink(tmp_path / "victim", tmp_path / ".f.3-1.vpc-part")
    with pytest.raises(VpcError):
        files.Upload(str(tmp_path), "f", 3, 1, False)
    assert (tmp_path / "victim").read_text() == "v"


def test_a_name_of_255_bytes_fits_and_long_names_do_not_join(tmp_path):
    one, two = "é" * 120 + "one", "é" * 120 + "two"
    first = files.Upload(str(tmp_path), one, 6, 1, False)
    first.write(b"abc")
    first.close()
    second = files.Upload(str(tmp_path), two, 6, 1, False)
    assert second.offset == 0
    second.write(b"123456")
    assert second.finish()["saved"].endswith(two)
    assert all(len(os.fsencode(n)) <= 255 for n in os.listdir(tmp_path))


def test_too_much_two_at_once_and_a_full_disk(tmp_path, monkeypatch):
    upload = files.Upload(str(tmp_path), "f", 3, 1, False)
    with pytest.raises(VpcError) as caught:
        files.Upload(str(tmp_path), "f", 3, 1, False)
    assert caught.value.code == "busy"
    with pytest.raises(VpcError):
        upload.write(b"four")
    upload.close()
    with pytest.raises(VpcError) as caught:
        files.Upload(str(tmp_path), "huge", 10**18, 1, False)
    assert caught.value.extra == {"reason": "full"}
    (tmp_path / "old").write_text("old")
    upload = files.Upload(str(tmp_path), "old", 3, 1, True)

    def full(*args):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "pwrite", full)
    with pytest.raises(VpcError) as caught:
        upload.write(b"new")
    assert caught.value.extra == {"reason": "full"} and (tmp_path / "old").read_text() == "old"
    assert sorted(os.listdir(tmp_path)) == [".f.3-1.vpc-part", "old"]       # the part of `old` gave its space back


def test_a_zip_of_folders_and_files_without_links_and_pipes(tmp_path):
    (tmp_path / "d" / "empty").mkdir(parents=True)
    (tmp_path / "d" / "f").write_bytes(DATA)
    (tmp_path / "d" / "locked").write_text("x")
    (tmp_path / "d" / "locked").chmod(0)
    os.symlink("/etc/hostname", tmp_path / "d" / "link")
    os.mkfifo(tmp_path / "d" / "pipe")
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "f").write_text("second")
    odd = os.fsencode(tmp_path) + b"/odd\xff"
    open(odd, "w").close()
    os.utime(odd, (0, 0))                                    # before 1980, which a zip cannot say
    out = io.BytesIO()
    files.zip_to(out.write, [str(tmp_path / "d"), str(tmp_path / "d" / "f"), str(tmp_path / "other" / "f"),
                             os.fsdecode(odd)])
    archive = zipfile.ZipFile(out)
    assert archive.testzip() is None
    names = set(archive.namelist())
    assert {"d/", "d/empty/", "d/f", "f", "f (2)", "odd�"} <= names and not {"d/link", "d/pipe"} & names
    assert archive.read("d/f") == DATA and archive.read("f (2)") == b"second"
    if os.geteuid():
        assert b"d/locked" in archive.read("NOT INCLUDED.txt")


def test_a_zip_that_fails_halfway_does_not_look_whole(tmp_path):
    (tmp_path / "a").write_text("a" * 1000)
    out = io.BytesIO()
    with pytest.raises(VpcError):
        files.zip_to(out.write, [str(tmp_path / "a"), str(tmp_path / "gone")])
    assert out.getvalue() and not zipfile.is_zipfile(out)


def test_a_file_that_vanishes_while_its_folder_is_zipped_is_named(tmp_path, monkeypatch):
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "stays").write_text("s")
    (tmp_path / "d" / "goes").write_text("g")
    looked = os.stat

    def gone(path, *args, **kwargs):
        if path == "goes":
            raise FileNotFoundError(2, "No such file or directory")
        return looked(path, *args, **kwargs)

    monkeypatch.setattr(os, "stat", gone)
    out = io.BytesIO()
    files.zip_to(out.write, [str(tmp_path / "d")])
    monkeypatch.undo()
    archive = zipfile.ZipFile(out)
    assert archive.read("d/stays") == b"s" and b"d/goes" in archive.read("NOT INCLUDED.txt")


def test_a_file_swapped_for_a_link_while_it_is_zipped_is_not_followed(tmp_path, monkeypatch):
    (tmp_path / "secret").write_text("secret")
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "f").write_text("harmless")
    opened = os.open

    def swap(path, *args, **kwargs):
        if path == "f" and not os.path.islink(tmp_path / "d" / "f"):
            os.unlink(tmp_path / "d" / "f")
            os.symlink(tmp_path / "secret", tmp_path / "d" / "f")
        return opened(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", swap)
    out = io.BytesIO()
    files.zip_to(out.write, [str(tmp_path / "d")])
    monkeypatch.undo()
    archive = zipfile.ZipFile(out)
    assert "d/f" not in archive.namelist() and b"d/f" in archive.read("NOT INCLUDED.txt")


def test_a_file_that_grows_is_sent_as_long_as_it_was(tmp_path, monkeypatch):
    path = tmp_path / "log"
    path.write_bytes(b"x" * 100)
    real = os.read

    def growing(fd, n):
        with open(path, "ab") as log:
            log.write(b"y" * 50)
        return real(fd, min(n, 30))

    monkeypatch.setattr(os, "read", growing)
    sent = []
    files.file_to(sent.append, str(path), 100)
    out = io.BytesIO()
    files.zip_to(out.write, [str(path)])
    monkeypatch.undo()
    assert b"".join(sent) == b"x" * 100
    assert len(zipfile.ZipFile(out).read("log")) < 1000


def test_a_file_that_got_shorter_is_an_error(tmp_path):
    (tmp_path / "f").write_text("ab")
    with pytest.raises(VpcError):
        files.file_to(lambda data: None, str(tmp_path / "f"), 10)
