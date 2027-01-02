"""Files from Telegram into a folder of this PC, against a Bot API of the test's own (vpc/tests/test_chatfiles_api.py)."""
import json
import os
import threading
import time
from pathlib import Path

import pytest

import chatfiles
from fakefiles import GB, Disk, allow, api, fails, home  # noqa: F401
from vpc.common.files import telegram
from vpc.common.protocol import VpcError
from vpc.tests.test_chatfiles_api import TOKEN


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
    for nonsense in (b"nonsense", b'XDG_DOWNLOAD_DIR="$HOME/T\xe9l\xe9chargements"\n'):     # the second is Latin-1
        dirs.write_bytes(nonsense)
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


def test_what_was_taken_while_the_clock_was_wrong_does_not_count_for_ever(api, home, monkeypatch):
    now = [time.time()]
    monkeypatch.setattr(chatfiles.time, "time", lambda: now[0])
    monkeypatch.setattr(chatfiles, "A_DAY", 2500)
    now[0] += 365 * 86400                                               # the clock is a year ahead
    for name in "ab":
        chatfiles.receive(api.add(name, b"x" * 1000), "in")
    now[0] -= 365 * 86400                                               # and is set right
    assert chatfiles.receive(api.add("c", b"x" * 1000), "in")["name"] == "c.bin"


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


def test_a_folder_whose_name_is_no_utf8(api, home):
    """The book writes such a name in another way than the disk has it."""
    folder = os.fsdecode(os.fsencode(home) + b"/T\xe9l")
    os.mkdir(folder)
    (home / "Music").mkdir()
    allow(home / "Music", folder)
    key, file = chatfiles.targets()[2]["key"], api.add("a") | {"message": 7}
    assert chatfiles.receive(file, key) == chatfiles.receive(file, key) and os.listdir(folder) == ["a.bin"]
    assert chatfiles.targets()[1]["key"] == key                         # the last used first


@pytest.mark.parametrize("junk", ['{"rows": 5}', '{"rows": [5]}', '{"rows": [{}], "hours": 7}', '{"hours": {"x": 1}}'])
def test_a_damaged_book_does_not_stop_his_files(api, home, junk):
    chatfiles.BOOK.parent.mkdir(parents=True)
    chatfiles.BOOK.write_text(junk)
    assert chatfiles.targets() and chatfiles.went() == []
    assert chatfiles.receive(api.add("a"), "in")["name"] == "a.bin" and [row["name"] for row in chatfiles.went()] == ["a.bin"]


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


def test_a_token_that_breaks_the_address(api, home, monkeypatch, caplog):
    """http.client puts the whole address into what it says about a character that it does not like."""
    monkeypatch.setattr(telegram, "API", "http://127.0.0.1:1")
    fails(lambda: chatfiles.receive(api.add("a"), "in"), "The line to Telegram broke.")
    assert "ConnectionRefusedError" in caplog.text and TOKEN not in caplog.text    # the class: for the journal only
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
