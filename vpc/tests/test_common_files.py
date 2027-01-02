"""Browsing and changing files, the code of files.* and rfiles.* (contracts 15, ui-terminal-files.md 3)."""
import hashlib
import os
import stat

import pytest

from vpc.common import files
from vpc.common.files import change
from vpc.common.protocol import VpcError, b64u, unb64u


def failure(call, *args, **kwargs) -> VpcError:
    with pytest.raises(VpcError) as caught:
        call(*args, **kwargs)
    return caught.value


def test_list_shows_folders_first_hides_dot_files_and_names_links(tmp_path):
    (tmp_path / "b.txt").write_text("hello")
    (tmp_path / "a").mkdir()
    (tmp_path / ".secret").touch()
    os.symlink("/etc", tmp_path / "link")
    found = files.list(str(tmp_path))
    assert [e["name"] for e in found["entries"]] == ["a", "b.txt", "link"]
    assert (found["total"], found["page_size"], found["path"]) == (3, 200, str(tmp_path))
    assert found["parent"] == str(tmp_path.parent)
    first, second, third = found["entries"]
    assert first["type"] == "dir" and second["type"] == "file" and second["size"] == 5
    assert third["type"] == "link" and third["target"] == "/etc"
    assert len(second["mode"]) == 4 and second["owner"] and isinstance(second["mtime"], int)
    assert ".secret" in [e["name"] for e in files.list(str(tmp_path), hidden=True)["entries"]]
    assert files.list("/")["parent"] is None


def test_list_sorts_and_pages_5000_entries(tmp_path):
    for n in range(5000):
        (tmp_path / f"f{n:05}").touch()
    (tmp_path / "f04999").write_text("x" * 9)
    page = files.list(str(tmp_path), page=24)
    assert page["total"] == 5000 and len(page["entries"]) == 200 and page["entries"][-1]["name"] == "f04999"
    assert files.list(str(tmp_path), page=25)["entries"] == []
    assert files.list(str(tmp_path), sort="size", desc=True)["entries"][0]["name"] == "f04999"


def test_names_with_a_newline_or_no_utf8(tmp_path):
    raw = os.fsencode(tmp_path) + b"/bad\xff\nname"
    open(raw, "w").close()
    entry = files.list(str(tmp_path))["entries"][0]
    assert entry["name"] == "bad�\nname" and unb64u(entry["b"]) == b"bad\xff\nname"
    path = os.fsdecode(raw)                                    # what registry.validate makes of path_b
    found = files.stat(path)
    assert unb64u(found["path_b"]) == raw and found["type"] == "file"
    found["path"].encode()                                     # JSON can carry it
    renamed = files.rename(path, "good")
    assert renamed["path"] == str(tmp_path / "good") and (tmp_path / "good").exists()


def test_stat(tmp_path):
    (tmp_path / "x.pdf").write_text("x")
    os.symlink("x.pdf", tmp_path / "l")
    found = files.stat(str(tmp_path / "x.pdf"))
    assert found["name"] == "x.pdf" and found["mime"] == "application/pdf" and found["can_read"] and found["can_write"]
    assert found["group"] and found["owner"]
    assert files.stat(str(tmp_path / "l"))["target"] == "x.pdf"
    gone = failure(files.stat, str(tmp_path / "none"))
    assert gone.code == "not_found" and gone.extra == {"reason": "gone"}


def test_a_webp_picture_is_known_on_every_python(tmp_path):
    """Python 3.10 and older have no such kind: the app would offer the picture as a file instead of showing it."""
    (tmp_path / "x.webp").write_bytes(b"RIFF")
    assert files.stat(str(tmp_path / "x.webp"))["mime"] == "image/webp"


@pytest.mark.parametrize("path", ["../x", "x", "", "/a/../etc/passwd", "/a\x00"])
def test_every_function_refuses_a_path_that_leaves(path):
    for call in (files.list, files.stat, files.read, files.mkdir, files.du_command):
        assert failure(call, path).code == "bad_args"


def test_read_gives_text_bytes_and_the_hash_of_a_whole_file(tmp_path):
    text = tmp_path / "t"
    text.write_bytes("é".encode() * 100)
    whole = files.read(str(text))
    assert whole["text"] == "é" * 100 and whole["binary"] is False and whole["size"] == 200
    assert whole["sha256"] == hashlib.sha256(text.read_bytes()).hexdigest()
    part = files.read(str(text), offset=1, limit=5)            # starts and ends inside a character
    assert part["text"] == "éé" and "sha256" not in part
    assert files.read(str(text), limit=4, tail=True)["text"] == "éé"
    (tmp_path / "b").write_bytes(b"\x00\x01\xff")
    binary = files.read(str(tmp_path / "b"))
    assert binary["binary"] is True and binary["b64"] == "AAH/" and "text" not in binary


def test_read_refuses_what_would_never_end(tmp_path):
    os.mkfifo(tmp_path / "pipe")
    assert failure(files.read, str(tmp_path / "pipe")).code == "refused"
    assert failure(files.read, "/dev/zero").code == "refused"


def test_write_saves_over_the_link_target_and_keeps_the_mode(tmp_path):
    real = tmp_path / "run.sh"
    real.write_text("old")
    real.chmod(0o750)
    os.symlink(real, tmp_path / "link")
    digest = hashlib.sha256(b"old").hexdigest()
    saved = files.write(str(tmp_path / "link"), "new\r\n", digest)
    assert real.read_bytes() == b"new\r\n" and stat.S_IMODE(real.stat().st_mode) == 0o750
    assert (tmp_path / "link").is_symlink() and saved["sha256"] == hashlib.sha256(b"new\r\n").hexdigest()
    assert sorted(os.listdir(tmp_path)) == ["link", "run.sh"]


def test_write_refuses_a_file_that_changed_since_it_was_read(tmp_path):
    (tmp_path / "f").write_text("theirs")
    assert failure(files.write, str(tmp_path / "f"), "mine", hashlib.sha256(b"old").hexdigest()).code == "busy"
    assert (tmp_path / "f").read_text() == "theirs" and os.listdir(tmp_path) == ["f"]


@pytest.mark.parametrize("fails", ["write", "fsync", "exchange"])      # exchange: the step that puts it in place
def test_a_save_that_is_cut_leaves_the_old_file_whole(tmp_path, monkeypatch, fails):
    (tmp_path / "f").write_text("old")

    def full(*args, **kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(change if fails == "exchange" else os, fails, full)
    error = failure(files.write, str(tmp_path / "f"), "new text", hashlib.sha256(b"old").hexdigest())
    monkeypatch.undo()
    assert error.code == "failed" and error.extra == {"reason": "full"}
    assert (tmp_path / "f").read_text() == "old" and os.listdir(tmp_path) == ["f"]


def test_mkdir_and_rename_never_overwrite(tmp_path):
    files.mkdir(str(tmp_path / "d"))
    assert (tmp_path / "d").is_dir()
    assert failure(files.mkdir, str(tmp_path / "d")).extra == {"reason": "exists"}
    (tmp_path / "a").write_text("a")
    (tmp_path / "b").write_text("b")
    assert failure(files.rename, str(tmp_path / "a"), "b").extra == {"reason": "exists"}
    assert failure(files.rename, str(tmp_path / "a"), "d").extra == {"reason": "exists"}
    assert (tmp_path / "b").read_text() == "b"
    for name in ("", ".", "..", "x/y", "a\nb", "a\x00", "n" * 256):
        assert failure(files.rename, str(tmp_path / "a"), name).code == "bad_args", repr(name)
        assert failure(files.mkdir, f"{tmp_path}/d/{name}").code in ("bad_args", "refused", "not_found"), repr(name)


def test_delete_needs_the_name_of_a_folder_typed_and_never_follows_a_link(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "precious").write_text("p")
    folder = tmp_path / "junk"
    (folder / "deep").mkdir(parents=True)
    os.symlink(outside, folder / "deep" / "to-outside")
    os.symlink(outside, tmp_path / "shortcut")
    asked = failure(files.delete, [str(folder)])
    assert asked.code == "refused" and asked.extra == {"reason": "typed", "name": "junk"} and folder.exists()
    assert failure(files.delete, [str(folder)], typed="jun").code == "refused"
    files.delete([str(folder)], typed="junk")
    files.delete([str(tmp_path / "shortcut")])                 # a link to a folder is a link: no name to type
    assert sorted(os.listdir(tmp_path)) == ["outside"] and (outside / "precious").read_text() == "p"


@pytest.mark.parametrize("root", ["/", "//", "/.", "/./"])
def test_delete_and_chmod_refuse_the_whole_disk(root):
    for call in (lambda: files.delete([root], typed=""), lambda: files.chmod([root], "700", recursive=True, typed="")):
        with pytest.raises(VpcError):
            call()


def test_a_folder_swapped_for_a_link_while_it_is_deleted(tmp_path, monkeypatch):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "precious").write_text("p")
    (tmp_path / "junk" / "sub").mkdir(parents=True)
    opened = os.open

    def swap(path, flags, *args, **kwargs):
        if path == "sub":
            os.rmdir(tmp_path / "junk" / "sub")
            os.symlink(outside, tmp_path / "junk" / "sub")
        return opened(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", swap)
    with pytest.raises(VpcError):
        files.delete([str(tmp_path / "junk")], typed="junk")
    assert (outside / "precious").read_text() == "p"


def test_chmod_and_chown_recurse_without_following_links(tmp_path):
    outside = tmp_path / "outside"
    outside.write_text("p")
    outside.chmod(0o600)
    folder = tmp_path / "d"
    (folder / "sub").mkdir(parents=True)
    (folder / "sub" / "f").touch()
    os.symlink(outside, folder / "sub" / "link")
    assert failure(files.chmod, [str(folder)], "755", recursive=True).extra["reason"] == "typed"
    files.chmod([str(folder)], "750", recursive=True, typed="d")
    for path in (folder, folder / "sub", folder / "sub" / "f"):
        assert stat.S_IMODE(path.stat().st_mode) == 0o750
    assert stat.S_IMODE(outside.stat().st_mode) == 0o600
    files.chmod([str(folder)], "600", recursive=True, typed="d")          # takes away the right to enter: still all
    folder.chmod(0o700)
    (folder / "sub").chmod(0o700)
    assert stat.S_IMODE((folder / "sub" / "f").stat().st_mode) == 0o600
    files.chmod([str(folder)], "000")
    files.chmod([str(folder)], "755", recursive=True, typed="d")          # gives it back to an unreadable folder
    assert stat.S_IMODE((folder / "sub" / "f").stat().st_mode) == 0o755
    me = str(os.getuid())
    files.chown([str(folder)], me, str(os.getgid()), recursive=True, typed="d")
    assert failure(files.chown, [str(folder)], "no-such-user-here", me).code == "bad_args"
    assert failure(files.chmod, [str(folder)], "999").code == "bad_args"


def test_a_folder_on_another_drive_inside_is_not_emptied(tmp_path, monkeypatch):
    (tmp_path / "d" / "drive").mkdir(parents=True)
    (tmp_path / "d" / "drive" / "photo").touch()
    looked = os.stat

    def other_device(path, *args, **kwargs):
        found = looked(path, *args, **kwargs)
        if path == "drive":
            return os.stat_result((found.st_mode, found.st_ino, found.st_dev + 1, *found[3:10]))
        return found

    monkeypatch.setattr(os, "stat", other_device)
    error = failure(files.delete, [str(tmp_path / "d")], typed="d")
    monkeypatch.undo()
    assert error.code == "refused" and (tmp_path / "d" / "drive" / "photo").exists()


def test_b64u_path_names_survive_the_whole_way(tmp_path):
    raw = os.fsencode(tmp_path) + b"/dir\xfe"
    files.mkdir(os.fsdecode(raw))
    entry = files.list(str(tmp_path))["entries"][0]
    assert b64u(b"dir\xfe") == entry["b"] and entry["type"] == "dir"
    assert unb64u(files.list(os.fsdecode(raw))["path_b"]) == raw
