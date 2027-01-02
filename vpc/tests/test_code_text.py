"""code.open and code.save as the page meets them (contracts 23.1), and the topic `code_files`."""
import errno
import hashlib
import json
import os
import stat
import time
from pathlib import Path

import pytest
from test_code_world import Repo, do, refused, scenario, topic

from vpc.agent.code import watch
from vpc.agent.code.secret import is_secret
from vpc.agent.code.text import save
from vpc.common.mask import holds_secret
from vpc.common.protocol import VpcError

LIMIT = 2 * 1024 * 1024
OPENED = {"path", "dir", "text", "size", "mtime", "sha256", "can_write", "secret", "project"}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@scenario
async def test_the_text_comes_as_it_stands_there(w, tmp_path):
    """Line ends, a mark at the beginning, tabs, a lone carriage return, signs of every length: nothing is made nicer."""
    text = "\ufeffone\r\ntwo\n\tthree\rfour\u2028 fünf 😀\x0c\n"
    path = tmp_path / "all kinds.txt"
    path.write_bytes(text.encode())
    found = await do(w, "code.open", path=str(path))
    assert set(found) == OPENED
    assert found["text"] == text and found["sha256"] == sha(text.encode()) and found["size"] == len(text.encode())
    assert (found["dir"], found["can_write"], found["secret"]) == (False, True, False)
    # the page gives back what it got, and the file is the same to the byte
    saved = await do(w, "code.save", path=str(path), text=found["text"], sha256=found["sha256"])
    assert set(saved) == {"size", "mtime", "sha256", "secret"} and saved["sha256"] == found["sha256"]
    assert path.read_bytes() == text.encode()


@scenario
async def test_what_does_not_open(w, tmp_path):
    exact, over, picture, latin = (tmp_path / name for name in ("exact.txt", "over.txt", "a.png", "latin.txt"))
    exact.write_bytes(b"x" * LIMIT)
    over.write_bytes(b"x" * (LIMIT + 1))
    picture.write_bytes(b"\x89PNG\0\0")
    latin.write_bytes("Größe".encode("latin-1"))
    os.mkfifo(tmp_path / "pipe")
    assert len((await do(w, "code.open", path=str(exact)))["text"]) == LIMIT
    answer = await w.b.req("code.open", path=str(over))
    assert (answer["code"], answer["extra"]) == ("refused", {"reason": "large", "size": LIMIT + 1})
    for path in (picture, latin, tmp_path / "pipe"):
        assert await refused(w, "code.open", path=str(path)) == ("refused", "binary")
    assert await refused(w, "code.open", path=str(tmp_path / "nothing")) == ("not_found", "gone")
    exact.chmod(0)
    assert await refused(w, "code.open", path=str(exact)) == ("refused", "permission")
    # 2 MiB that JSON writes with six letters each do not fit into one message
    (tmp_path / "signs").write_bytes(b"\x01" * LIMIT)
    assert await refused(w, "code.open", path=str(tmp_path / "signs")) == ("refused", "large")


@scenario
async def test_the_project_of_a_path(w, tmp_path):
    projects = w.home / "CODE_FILES"
    repo = Repo(tmp_path / "face detect", w.home)
    repo.write("src/app.ts", "let a = 1;\n")
    (projects / "plain" / "deep").mkdir(parents=True)
    (projects / "plain" / "deep" / "a.txt").write_text("x")
    (tmp_path / "lonely").mkdir()
    (tmp_path / "lonely" / "a.txt").write_text("x")
    (tmp_path / "out.txt").symlink_to(repo.root / "src" / "app.ts")

    async def of(path):
        return (await do(w, "code.open", path=str(path)))["project"]
    here = {"root": str(repo.root), "name": "face detect", "git": True}
    assert await of(repo.root / "src" / "app.ts") == here
    folder = await do(w, "code.open", path=str(repo.root / "src"))
    assert folder == {"path": str(repo.root / "src"), "dir": True, "project": here}
    assert await of(projects / "plain" / "deep" / "a.txt") == {"root": str(projects / "plain"), "name": "plain", "git": False}
    assert await of(tmp_path / "lonely" / "a.txt") == {"root": str(tmp_path / "lonely"), "name": "lonely", "git": False}
    (tmp_path / "lonely" / ".git").mkdir()              # empty: git would take the one above
    assert (await of(tmp_path / "lonely" / "a.txt"))["git"] is False
    # a link is followed, and belongs to the folder in which it lies
    link = await do(w, "code.open", path=str(tmp_path / "out.txt"))
    assert link["text"] == "let a = 1;\n" and link["project"]["root"] == str(tmp_path)


@scenario
async def test_saving_never_goes_over_what_he_has_not_seen(w, tmp_path):
    path = tmp_path / "app.ts"
    path.write_text("one\n")
    path.chmod(0o750)
    first = await do(w, "code.open", path=str(path))
    path.write_text("one, by Claude\n")
    assert (await refused(w, "code.save", path=str(path), text="mine\n", sha256=first["sha256"]))[0] == "busy"
    assert path.read_text() == "one, by Claude\n"
    seen = await do(w, "code.open", path=str(path))
    saved = await do(w, "code.save", path=str(path), text="both\n", sha256=seen["sha256"])
    assert path.read_text() == "both\n" and stat.S_IMODE(path.stat().st_mode) == 0o750
    assert saved["sha256"] == sha(b"both\n") and saved["size"] == 5 and abs(saved["mtime"] - time.time()) < 60
    # through a link: the file behind it, and the link stays one
    link = tmp_path / "link.ts"
    link.symlink_to(path)
    await do(w, "code.save", path=str(link), text="via link\n", sha256=saved["sha256"])
    assert link.is_symlink() and path.read_text() == "via link\n"
    path.unlink()
    assert (await refused(w, "code.save", path=str(path), text="x", sha256=saved["sha256"]))[0] == "not_found"


@scenario
async def test_claude_writes_in_the_very_moment_of_saving(w, tmp_path):
    """After the comparison and before the new text takes its place. The page hears `busy`, reads again, and has both texts."""
    path = tmp_path / "app.ts"
    path.write_text("one\n")
    opened = await do(w, "code.open", path=str(path))
    sync = os.fsync

    def between(fd):
        sync(fd)
        w.patch.setattr(os, "fsync", sync)
        (tmp_path / "by claude").write_text("one, by Claude\n")
        os.replace(tmp_path / "by claude", path)
    w.patch.setattr(os, "fsync", between)
    assert (await refused(w, "code.save", path=str(path), text="mine\n", sha256=opened["sha256"]))[0] == "busy"
    theirs = await do(w, "code.open", path=str(path))
    assert theirs["text"] == "one, by Claude\n" and [p.name for p in tmp_path.iterdir() if "vpc-part" in p.name] == []
    await do(w, "code.save", path=str(path), text="mine, having seen Claude's\n", sha256=theirs["sha256"])
    assert path.read_text() == "mine, having seen Claude's\n"


@scenario
async def test_a_new_file(w, tmp_path):
    path = tmp_path / "new.py"
    made = await do(w, "code.save", path=str(path), text="", sha256="")
    assert path.read_bytes() == b"" and made["sha256"] == sha(b"")
    path.write_text("somebody wrote this\n")
    assert (await refused(w, "code.save", path=str(path), text="", sha256=""))[0] == "busy"
    assert path.read_text() == "somebody wrote this\n"
    assert (await refused(w, "code.save", path=str(tmp_path / "no" / "a.py"), text="", sha256=""))[0] == "not_found"
    for text in ("a\0b", "\ud800", "x" * (LIMIT + 1)):
        assert (await refused(w, "code.save", path=str(tmp_path / "b"), text=text, sha256=""))[0] == "bad_args"
    with pytest.raises(VpcError) as error:              # letters that fit, bytes that do not
        save(str(tmp_path / "b"), "ü" * (LIMIT // 2 + 1), "")
    assert error.value.code == "bad_args" and not (tmp_path / "b").exists()


@scenario
async def test_a_full_disk_leaves_the_old_file_whole(w, tmp_path):
    path = tmp_path / "app.ts"
    path.write_text("the old text\n")
    opened = await do(w, "code.open", path=str(path))
    write = os.write

    def full(fd, data):
        if os.readlink(f"/proc/self/fd/{fd}").startswith(str(tmp_path)):
            write(fd, bytes(data)[:3])
            raise OSError(errno.ENOSPC, "No space left on device")
        return write(fd, data)
    w.patch.setattr(os, "write", full)
    assert await refused(w, "code.save", path=str(path), text="a new text\n" * 9, sha256=opened["sha256"]) == ("failed", "full")
    w.patch.setattr(os, "write", write)
    assert path.read_text() == "the old text\n" and [p.name for p in tmp_path.iterdir() if "vpc-part" in p.name] == []


@scenario
async def test_files_he_may_not_write(w, tmp_path):
    path = tmp_path / "a" / "read.txt"
    path.parent.mkdir()
    path.write_text("x")
    path.chmod(0o444)
    assert (await do(w, "code.open", path=str(path)))["can_write"] is False
    path.chmod(0o644)
    path.parent.chmod(0o555)            # the new text is written beside the old one
    assert (await do(w, "code.open", path=str(path)))["can_write"] is False
    path.parent.chmod(0o755)
    assert (await do(w, "code.open", path="/etc/hostname"))["can_write"] is False
    w.patch.setattr(os, "geteuid", lambda: os.getuid() + 1)     # somebody else's, though his group may write it: its owner would change
    assert (await do(w, "code.open", path=str(path)))["can_write"] is False


@scenario
async def test_the_files_that_are_open_are_watched(w, tmp_path):
    a, b = tmp_path / "a.ts", tmp_path / "b.ts"
    a.write_text("one")
    b.write_text("two")
    paths = [str(a), str(b), str(tmp_path / "never")]
    rows = (await topic(w, "code_files", paths=paths))["rows"]
    assert rows[0] == {"path": str(a), "sha256": sha(b"one"), "size": 3, "mtime": int(a.stat().st_mtime)}
    assert rows[1]["sha256"] == sha(b"two") and rows[2] == {"path": paths[2], "gone": True}
    b.unlink()
    a.write_bytes(b"x" * (LIMIT + 1))
    rows = (await topic(w, "code_files", paths=paths))["rows"]
    assert rows[1] == {"path": str(b), "gone": True} and rows[0]["sha256"] == "" and rows[0]["size"] == LIMIT + 1
    for wrong in (["relative"], [str(a)] * 13, "x", [1], None):
        assert (await topic(w, "code_files", paths=wrong))["code"] == "bad_args"


def test_two_changes_in_one_tick_of_the_disk_are_two(tmp_path, monkeypatch):
    """The same size and the same time, as when Claude writes twice in a moment: the second one is seen too, also on a disk whose clock is coarse."""
    monkeypatch.setattr(watch, "_mark", lambda found: (found.st_ino, found.st_size, found.st_mtime_ns))
    path = tmp_path / "a"
    now = time.time_ns()
    for text in ("one", "two"):
        path.write_text(text)
        os.utime(path, ns=(now, now))
        assert watch.rows([str(path)])["rows"][0]["sha256"] == sha(text.encode())
    os.utime(path, ns=(1, 1))
    assert watch.rows([str(path)])["rows"][0]["sha256"] == sha(b"two")


TOKEN = "ghp_" + "EXAMPLE1b2" * 4
KEY = "-----BEGIN EXAMPLE KEY-----\nnothing\n"


@pytest.mark.parametrize("path, text, secret", [
    ("/p/.env", "", True), ("/p/.env.local", "", True), ("/p/.env.example", "A=1", False), ("/p/.env.dist", "", False),
    ("/h/.netrc", "", True), ("/h/id_ed25519", "", True), ("/h/id_ed25519.pub", "", False), ("/p/id_card.tsx", "", False),
    ("/p/server.pem", "", True), ("/h/.ssh/config", "", True), ("/h/.aws/x", "", True), ("/h/.config/gh/hosts.yml", "", True),
    ("/p/token.txt", "", True), ("/p/credentials.json", "", True), ("/p/token.ts", "", False), ("/p/README.md", "", False),
    ("/p/app.py", f"T = '{TOKEN}'", True), ("/p/notes.md", KEY, True), ("/p/app.py", "bot = '123456789:" + "A" * 35 + "'", True),
    ("/p/app.py", "password = input()\ntoken = get_token('abcdefgh')", False),
    ("/p/app.yaml", "db:\n  password: hunter22\n", True), ("/p/app.yaml", "db:\n  password: $DB_PASSWORD\n", False),
    ("/p/app.yaml", "password: x1\n", False), ("/p/a.json", '{\n  "apiKey": "abcdef123",\n}', True),
    ("/p/a.json", '{\n  "keyboard": "abcdef123"\n}', False), ("/p/a.toml", "secret_file = '/run/secret'", False),
    ("/p/a.txt", "password: hunter22", False),
    # A value that is only a version number is none (contracts 23.1); a number that is a password still is.
    ("/p/package.json", '{\n  "cookie": "^0.7.2",\n  "jsonwebtoken": "9.0.2-rc.1"\n}', False),
    ("/p/package.json", '{"cookie": ">=0.7.x", "token": "v1.22.0"}', False),
    ("/p/a.json", '{"password": "123456"}', True), ("/p/app.yaml", "password: 12345678\n", True),
])
def test_of_which_files_no_draft_is_kept(path, text, secret):
    assert is_secret(path, text) is secret


@pytest.mark.parametrize("text, secret", json.loads((Path(__file__).parent / "data/code/secrets.json").read_text()))
def test_pc_and_page_call_the_same_text_a_secret(text, secret):
    """The page looks itself before it keeps a draft (lib/secrets.ts), and its test reads the same cases."""
    assert is_secret("/p/notes.md", text) is holds_secret(text) is secret


@scenario
async def test_a_file_becomes_secret_with_what_he_saves(w, tmp_path):
    path = tmp_path / "app.py"
    path.write_text("a = 1\n")
    opened = await do(w, "code.open", path=str(path))
    assert opened["secret"] is False
    assert (await do(w, "code.save", path=str(path), text=f"a = '{TOKEN}'\n", sha256=opened["sha256"]))["secret"] is True
    (tmp_path / "plain.txt").symlink_to(tmp_path / ".env")
    (tmp_path / ".env").write_text("A=1")
    assert (await do(w, "code.open", path=str(tmp_path / "plain.txt")))["secret"] is True
