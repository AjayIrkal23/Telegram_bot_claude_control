"""Files between Telegram and a folder of this PC, against a Bot API of the test's own (vpc/tests/test_chatfiles_api.py)."""
import asyncio
import json
import os
import subprocess
import sys
import threading
import time
import traceback
from collections import namedtuple
from pathlib import Path

import pytest

import agent
import chatfiles
from vpc.common.files import telegram
from vpc.common.protocol import VpcError
from vpc.tests.test_chatfiles_api import TOKEN, FakeApi

Disk = namedtuple("Disk", "f_bavail f_frsize")
GB = 10**9


@pytest.fixture
def api(monkeypatch):
    made = FakeApi()
    monkeypatch.setattr(telegram, "API", made.url)
    yield made
    made.close()


@pytest.fixture
def home(monkeypatch, tmp_path):
    """A home folder of the test's own, with the .env of a bot, on a disk with 100 GB of room."""
    monkeypatch.setenv("HOME", str(tmp_path))
    for name in ("TELEGRAM_BOT_TOKEN", "ALLOWED_USER_IDS", "PC_NAME"):
        monkeypatch.delenv(name, raising=False)
    (tmp_path / ".env").write_text(f"TELEGRAM_BOT_TOKEN={TOKEN}\nALLOWED_USER_IDS=1, 2\nPC_NAME=mercy\n")
    monkeypatch.setattr(chatfiles, "ENV", tmp_path / ".env")
    monkeypatch.setattr(chatfiles, "ALLOWED", tmp_path / ".local/state/vpc/chat-folders.json")
    monkeypatch.setattr(chatfiles, "BOOK", tmp_path / ".cache/went.json")
    monkeypatch.setattr(chatfiles, "QUESTIONS", tmp_path / ".cache/files.json")
    monkeypatch.setattr(chatfiles.os, "statvfs", lambda path: Disk(100 * GB, 1))
    return tmp_path


def allow(*folders) -> None:
    chatfiles.ALLOWED.parent.mkdir(parents=True, exist_ok=True)
    chatfiles.ALLOWED.write_text(json.dumps({"folders": [str(folder) for folder in folders]}))


def fails(work, *words: str) -> str:
    """The sentence of a refusal. Whatever failed, the token stands nowhere in the error, its causes and what is printed of it."""
    try:
        work()
    except (chatfiles.Trouble, VpcError) as e:
        error, seen = e, []
        while error:
            seen.append(error)
            error = error.__cause__ or error.__context__
        told = "".join(traceback.format_exception(e)) + "".join(f"{one!r} {vars(one)}" for one in seen)
        assert TOKEN not in told and "secret" not in told, told
        assert all(word in str(e) for word in words), str(e)
        return str(e)
    raise AssertionError("it went through")


# into the PC

def test_a_file_arrives_in_from_telegram(api, home):
    got = chatfiles.receive(api.add("report", b"%PDF" * 1000) | {"name": "../../../.config/autostart/evil.desktop"}, "in")
    folder = home / "Downloads/From Telegram"
    assert got == {"name": "evil.desktop", "folder": str(folder), "size": 4000}
    assert (folder / "evil.desktop").read_bytes() == b"%PDF" * 1000
    assert not (folder / "evil.desktop").stat().st_mode & 0o111        # nobody may run it
    assert not (home / ".config").exists() and os.listdir(folder) == ["evil.desktop"]
    assert api.asked == ["getFile", "file"]


def test_no_file_takes_the_place_of_another(api, home):
    folder = home / "Downloads/From Telegram"
    folder.mkdir(parents=True)
    (folder / "a.txt").write_text("mine")
    names = [chatfiles.receive(api.add(f"f{i}", bytes([i]) * 10) | {"name": "a.txt"}, "in")["name"] for i in range(3)]
    assert names == ["a (2).txt", "a (3).txt", "a (4).txt"] and (folder / "a.txt").read_text() == "mine"
    assert [(folder / name).read_bytes()[0] for name in names] == [0, 1, 2]


def test_a_name_that_is_taken_in_the_last_moment(api, home, monkeypatch):
    folder, real = home / "Downloads/From Telegram", chatfiles.Upload

    class Late(real):
        def write(self, data):
            super().write(data)
            if self.name == "a.txt":
                (folder / "a.txt").write_text("somebody else was faster")

    monkeypatch.setattr(chatfiles, "Upload", Late)
    assert chatfiles.receive(api.add("f") | {"name": "a.txt"}, "in")["name"] == "a (2).txt"
    assert (folder / "a.txt").read_text() == "somebody else was faster" and sorted(os.listdir(folder)) == ["a (2).txt", "a.txt"]


def test_what_has_no_name_is_called_by_its_kind_and_time(api, home):
    at = int(time.mktime((2026, 12, 23, 8, 31, 0, 0, 0, -1)))
    given = api.add("p", path="photos/file_7.jpg") | {"name": "", "kind": "photo", "at": at}
    assert chatfiles.receive(given, "in")["name"] == "Photo 2026-12-23 08.31.jpg"
    assert chatfiles.receive(given | {"message": 2}, "in")["name"] == "Photo 2026-12-23 08.31 (2).jpg"
    voice = api.add("v", path="voice/file_8.oga") | {"name": None, "kind": "voice", "at": at}
    assert chatfiles.receive(voice, "in")["name"] == "Voice 2026-12-23 08.31.oga"


def test_the_folders_that_take_files(api, home):
    music, work, ssh, gone = home / "Music", home / "CODE/RLIPL", home / ".ssh", home / "gone"
    for folder in (music, work, ssh, home / "Private"):
        folder.mkdir(parents=True)
    (home / "Link").symlink_to(home / "Private")
    assert chatfiles.targets() == [{"key": "in", "label": "From Telegram"}]
    allow(music, work, ssh, gone, home / "Link", "/", "relative", home / "CODE/../Private")
    found = chatfiles.targets()
    assert [one["label"] for one in found] == ["From Telegram", "Music", "RLIPL"]      # nothing hidden, no link, nothing that is gone
    assert all(len(one["key"]) <= 10 for one in found)
    chatfiles.receive(api.add("a"), found[2]["key"])
    assert (work / "a.bin").exists()
    assert [one["label"] for one in chatfiles.targets()] == ["From Telegram", "RLIPL", "Music"]    # the last used first
    (home / "b/Music").mkdir(parents=True)
    allow(music, home / "b/Music")
    assert [one["label"] for one in chatfiles.targets()] == ["From Telegram", f"{home.name}/Music", "b/Music"]
    for nonsense in ("[]", '{"folders": 5}', '{"folders": [5]}', "{"):
        chatfiles.ALLOWED.write_text(nonsense)
        assert [one["key"] for one in chatfiles.targets()] == ["in"]


def test_a_target_that_is_not_on_the_list_is_refused(api, home):
    music = home / "Music"
    music.mkdir()
    allow(music)
    key = chatfiles.targets()[1]["key"]
    for forged in ("", "nonsense", str(music), "../Music", "/etc", None):
        fails(lambda: chatfiles.receive(api.add("a"), forged), "mercy takes no files")
    allow()                                                             # taken back in the app: the old button is worth nothing
    fails(lambda: chatfiles.receive(api.add("a"), key), "mercy takes no files")
    assert api.asked == [] and not os.listdir(music)


def test_the_download_folder_has_the_name_that_the_desktop_gave_it(home):
    (home / ".config").mkdir()
    dirs = home / ".config/user-dirs.dirs"
    dirs.write_text('# x\nXDG_DESKTOP_DIR="$HOME/D"\nXDG_DOWNLOAD_DIR="$HOME/ಡೌನ್"\n')
    assert chatfiles.downloads() == home / "ಡೌನ್"
    dirs.write_text('XDG_DOWNLOAD_DIR="/data/in"\n')
    assert chatfiles.downloads() == Path("/data/in")
    dirs.write_text("nonsense")
    assert chatfiles.downloads() == home / "Downloads"


def test_what_is_too_large_is_not_tried(api, home, monkeypatch):
    fails(lambda: chatfiles.receive(api.add("a") | {"size": 21_000_000}, "in"), "20 MB")
    assert api.asked == []
    big = api.add("b", b"x" * (20 * 2**20 + 1)) | {"size": None}       # Telegram may leave the size out
    fails(lambda: chatfiles.receive(big, "in"), "20 MB")
    assert api.asked == ["getFile"]
    monkeypatch.setattr(telegram, "IN", 500)                            # and what it says may be wrong
    api.next = [(200, {"ok": True, "result": {"file_path": "documents/a.bin"}})]
    fails(lambda: chatfiles.receive(api.add("a", path="documents/a.bin") | {"size": 10}, "in"), "20 MB")
    assert os.listdir(home / "Downloads/From Telegram") == []


def test_a_disk_that_is_nearly_full(api, home, monkeypatch):
    file = api.add("a", b"x" * 1000)
    monkeypatch.setattr(chatfiles.os, "statvfs", lambda path: Disk(5 * GB + 999, 1))
    fails(lambda: chatfiles.receive(file, "in"), "The disk of mercy is nearly full.")
    assert api.asked == []
    fails(lambda: chatfiles.receive(file | {"size": 1}, "in"), "nearly full")       # the true size counts
    monkeypatch.setattr(chatfiles.os, "statvfs", lambda path: Disk(5 * GB + 1000, 1))
    assert chatfiles.receive(file, "in")["size"] == 1000
    assert os.listdir(home / "Downloads/From Telegram") == ["a.bin"]


def test_at_most_2_gb_within_a_day(api, home, monkeypatch):
    now = [time.time()]
    monkeypatch.setattr(chatfiles.time, "time", lambda: now[0])
    monkeypatch.setattr(chatfiles, "A_DAY", 2500)
    for name in "ab":
        chatfiles.receive(api.add(name, b"x" * 1000), "in")
    fails(lambda: chatfiles.receive(api.add("c", b"x" * 1000), "in"), "within a day")
    asked = len(api.asked)
    fails(lambda: chatfiles.receive(api.add("c", b"x" * 1000), "in"), "within a day")
    assert len(api.asked) == asked                                      # it is not even fetched
    fails(lambda: chatfiles.receive(api.add("c", b"x" * 1000) | {"size": 1}, "in"), "within a day")
    now[0] += 20 * 3600
    fails(lambda: chatfiles.receive(api.add("c", b"x" * 1000), "in"), "within a day")
    now[0] += 5 * 3600
    assert chatfiles.receive(api.add("c", b"x" * 1000), "in")["name"] == "c.bin"
    assert sum(json.loads(chatfiles.BOOK.read_text())["hours"].values()) == 1000    # what failed has not been counted


def test_many_at_once_do_not_pass_the_limit_together(api, home, monkeypatch):
    monkeypatch.setattr(chatfiles, "A_DAY", 3500)
    given, done = [api.add(f"n{i}", b"x" * 1000) for i in range(8)], []

    def one(file):
        try:
            done.append(chatfiles.receive(file | {"name": "same.txt"}, "in")["name"])
        except chatfiles.Trouble:
            pass
    threads = [threading.Thread(target=one, args=(file,)) for file in given]
    [thread.start() for thread in threads]
    [thread.join() for thread in threads]
    assert sorted(done) == ["same (2).txt", "same (3).txt", "same.txt"] == sorted(os.listdir(home / "Downloads/From Telegram"))


def test_asked_again_because_the_answer_got_lost(api, home):
    """The line to girni breaks after the file was saved: a second try does not make a second file."""
    file = api.add("a") | {"message": 7}
    first = chatfiles.receive(file, "in")
    assert chatfiles.receive(file, "in") == first and api.asked == ["getFile", "file"]
    assert chatfiles.receive(file | {"message": 8}, "in")["name"] == "a (2).bin"    # sent a second time on purpose
    Path(first["folder"], first["name"]).unlink()
    assert chatfiles.receive(file, "in")["name"] == "a.bin" and api.asked == ["getFile", "file"] * 3


@pytest.mark.parametrize("trouble", [
    ["drop"], ["good", "drop"], ["good", "cut"], [(401, {"ok": False, "description": f"Unauthorized {TOKEN}"})], [(502, b"<html>")],
    [(200, {"ok": True, "result": {"file_path": "documents/a.bin"}}), "cut"],                       # it may leave the size out
    [(200, {"ok": True, "result": {"file_path": "documents/a.bin", "file_size": 99_999}})],
    ["good", (404, {"ok": False})], [(200, b"[]")], [(200, b"nonsense")], [(200, {"ok": True})],
    [(429, {"ok": False, "description": "Too Many Requests", "parameters": {"retry_after": 900}})]])
def test_trouble_with_telegram_leaves_nothing_behind(api, home, trouble):
    api.next = list(trouble)
    file = api.add("a", b"y" * 100_000, path="documents/a.bin")
    fails(lambda: chatfiles.receive(file, "in"))
    assert os.listdir(home / "Downloads/From Telegram") == [] and chatfiles.went() == []
    assert chatfiles.receive(file, "in")["size"] == 100_000             # and the next try works


def test_a_token_that_breaks_the_address(api, home, monkeypatch):
    """http.client puts the whole address into what it says about a character that it does not like."""
    monkeypatch.setattr(telegram, "API", "http://127.0.0.1:1")
    fails(lambda: chatfiles.receive(api.add("a"), "in"), "ConnectionRefusedError")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN + " \x7f")
    fails(lambda: chatfiles.receive(api.add("a"), "in"), "broke")
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN")
    chatfiles.ENV.write_text("PC_NAME=mercy\n")
    fails(lambda: chatfiles.receive(api.add("a"), "in"), "mercy does not have the token")


def test_a_short_wait_that_telegram_asks_for_is_kept(api, home, monkeypatch):
    slept = []
    monkeypatch.setattr(telegram.time, "sleep", slept.append)
    api.next = [(429, {"ok": False, "description": "Too Many Requests", "parameters": {"retry_after": 3}})]
    assert chatfiles.receive(api.add("a"), "in")["name"] == "a.bin" and slept == [3]


def test_a_full_disk_while_it_is_saved(api, home, monkeypatch):
    def full(self, data):
        raise VpcError("failed", "The disk is full.", {"reason": "full"})
    monkeypatch.setattr(chatfiles.Upload, "write", full)
    fails(lambda: chatfiles.receive(api.add("a"), "in"), "disk is full")
    assert os.listdir(home / "Downloads/From Telegram") == []


# out of the PC

def make(folder: Path, name: str, size: int = 10) -> str:
    path = folder / name
    with open(path, "wb") as file:
        file.write(b"d" * min(size, 10))
        file.truncate(size)
    return str(path)


def test_files_go_as_documents_in_albums_of_ten(api, home):
    paths = [make(home, f"n{i:02}.jpg") for i in range(12)]
    assert chatfiles.send_files(paths, 2) == {"sent": 12, "too_large": [], "failed": [], "why": ""}
    assert [(one["method"], one["chat_id"], len(one["files"])) for one in api.sent] == [("sendMediaGroup", "2", 10), ("sendMediaGroup", "2", 2)]
    assert api.sent[0]["media"] == [{"type": "document", "media": f"attach://f{i}"} for i in range(10)]
    assert api.sent[0]["files"][3] == ("n03.jpg", b"d" * 10)
    assert chatfiles.send_files([make(home, 'a "ಫ" b.txt')])["sent"] == 1                           # to the first of ALLOWED_USER_IDS
    assert (api.sent[2]["method"], api.sent[2]["chat_id"], api.sent[2]["files"][0][0]) == ("sendDocument", "1", "a %22ಫ%22 b.txt")
    assert api.sent[2]["disable_content_type_detection"] == "true"
    rows = chatfiles.went()
    assert len(rows) == 13 and rows[0].items() >= {"dir": "down", "name": "n00.jpg", "folder": str(home), "size": 10, "via": "chat"}.items()


def test_files_go_only_to_him(api, home):
    path = make(home, "a.txt")
    for chat in (3, -100123, 0, "", "x"):
        fails(lambda: chatfiles.send_files([path], chat), "owner")
    chatfiles.ENV.write_text(f"TELEGRAM_BOT_TOKEN={TOKEN}\nALLOWED_USER_IDS=\n")
    for chat in (None, 1, ""):
        fails(lambda: chatfiles.send_files([path], chat), "owner")
    assert api.asked == []


def test_what_cannot_go_is_named_and_the_rest_goes(api, home, monkeypatch):
    (home / "folder").mkdir()
    (home / "link").symlink_to(home / ".env")
    os.mkfifo(home / "pipe")
    paths = [make(home, "film.mp4", 50_000_001), str(home / "folder"), str(home / "link"), str(home / "pipe"), make(home, "none.txt", 0),
             str(home / "gone.txt"), make(home, "a.txt")]
    assert chatfiles.send_files(paths, 1) == {"sent": 1, "too_large": ["film.mp4"], "why": "",
                                              "failed": ["folder", "link", "pipe", "none.txt (empty)", "gone.txt"]}
    assert api.names() == [["a.txt"]]
    with pytest.raises(OSError):                                        # a file that became a link after it was looked at
        telegram._content(str(home / "link"))
    halves = [make(home, f"half{i}.bin", 30_000_000) for i in range(2)]                             # together too much for one message
    assert telegram.albums(halves)[0] == [[halves[0]], [halves[1]]]


def test_an_album_that_does_not_arrive(api, home):
    paths = [make(home, f"n{i:02}") for i in range(11)]
    api.next = ["drop"]
    got = chatfiles.send_files(paths, 1)
    assert got["sent"] == 1 and got["failed"] == [f"n{i:02}" for i in range(10)] and "line to Telegram broke" in got["why"]
    assert api.asked == ["sendMediaGroup", "sendDocument"]             # never twice: it may have arrived all the same
    assert TOKEN not in json.dumps(got) and [row["name"] for row in chatfiles.went()] == ["n10"]


# what is remembered, and the door of the other PC

def test_questions_are_kept_for_both_bots(home):
    for i in range(25):
        chatfiles.keep_files(5, {"id": f"q{i}", "files": []})
    assert chatfiles.kept_files(5, "q24") == {"id": "q24", "files": []} and chatfiles.kept_files(5, "q0") is None
    assert chatfiles.kept_files(6, "q24") is None and [chat for chat, _ in chatfiles.questions()] == [5] * 20
    assert chatfiles.QUESTIONS.stat().st_mode & 0o777 == 0o600
    chatfiles.QUESTIONS.write_text("[]")
    assert chatfiles.questions() == []


def test_the_program_that_ssh_and_the_app_start(api, home):
    """`python agent.py` as girni runs it: no settings but the .env beside it, and no token in what it prints."""
    code = home / "bot"
    code.mkdir()
    here = Path(agent.__file__).parent
    for name in ("agent", "account", "github", "history", "projects", "sessions", "chatfiles"):
        (code / f"{name}.py").write_bytes((here / f"{name}.py").read_bytes())
    (code / "vpc").symlink_to(here / "vpc")
    (code / ".env").write_bytes((home / ".env").read_bytes())

    def call(op, **args):
        done = subprocess.run([sys.executable, "-B", str(code / "agent.py")], input=json.dumps({"op": op, "args": args}), text=True, timeout=30,
                              capture_output=True, env={"HOME": str(home), "PATH": os.environ["PATH"], "TELEGRAM_API": api.url})
        assert TOKEN not in done.stdout + done.stderr
        return json.loads(done.stdout.splitlines()[-1])

    assert call("targets") == {"ok": [{"key": "in", "label": "From Telegram"}]}
    if os.statvfs("/").f_bavail * os.statvfs("/").f_frsize > 6 * GB:
        assert call("receive", file=api.add("a"), target="in")["ok"]["name"] == "a.bin"
    assert "takes no files" in call("receive", file=api.add("a"), target="x")["error"]
    assert call("send_files", paths=[make(home, "b.txt")], chat=1)["ok"]["sent"] == 1
    assert "owner" in call("send_files", paths=[make(home, "b.txt")], chat=99)["error"]
    api.next = ["drop"]
    assert "broke" in call("receive", file=api.add("c"), target="in")["error"]


def test_a_request_to_the_app(home, monkeypatch):
    async def run():
        monkeypatch.setenv("XDG_RUNTIME_DIR", str(home))
        with pytest.raises(RuntimeError, match="Docketrun Assist is not running on mercy."):
            await agent.vpc("page")
        got = []

        async def serve(reader, writer):
            got.append(json.loads(await reader.readline()))
            writer.write(json.dumps({"error": "No."} if got[-1]["cmd"] == "bad" else {"ok": {"up": True}}).encode() + b"\n")
            writer.close()
        (home / "vpc").mkdir()
        server = await asyncio.start_unix_server(serve, str(home / "vpc/ctl.sock"))
        assert await agent.vpc("page") == {"up": True}
        with pytest.raises(RuntimeError, match="No."):
            await agent.vpc("bad", {"id": "x"})
        assert got == [{"cmd": "page", "args": {}}, {"cmd": "bad", "args": {"id": "x"}}]
        server.close()
    asyncio.run(run())


def test_the_new_actions_can_be_called_from_the_other_pc():
    assert {"targets", "receive", "send_files", "keep_files", "kept_files", "vpc"} <= set(agent.OPS)
