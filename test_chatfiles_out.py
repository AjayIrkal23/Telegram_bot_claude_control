"""Files of this PC into the chat, what both bots remember of a question, and the doors that ssh and the app use."""
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import agent
import chatfiles
from fakefiles import GB, api, fails, home  # noqa: F401
from vpc.common.files import telegram
from vpc.tests.test_chatfiles_api import TOKEN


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


def test_what_cannot_go_is_named_and_the_rest_goes(api, home):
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


def test_files_that_went_are_told_as_sent_when_the_book_cannot_be_opened(api, home):
    """Otherwise "Try again" sends them a second time."""
    chatfiles.BOOK.with_suffix(".lock").mkdir(parents=True)                  # it cannot be opened, as on a disk that went read-only
    assert chatfiles.send_files([make(home, "a.txt")], 1) == {"sent": 1, "too_large": [], "failed": [], "why": ""}
    assert api.names() == [["a.txt"]]


# what is remembered, and the door of the other PC

def test_the_settings_are_those_of_the_file_that_bot_env_names_else_of_the_installed_one(home, monkeypatch):
    installed, named = home / ".config/claude-rc-bot/bot.env", home / "named.env"
    installed.parent.mkdir(parents=True)
    installed.write_text("PC_NAME=installed\n")
    named.write_text("PC_NAME=named\n")
    assert chatfiles.settings(chatfiles.ENV)["PC_NAME"] == "installed"
    monkeypatch.setenv("BOT_ENV", str(named))
    assert chatfiles.settings(chatfiles.ENV)["PC_NAME"] == "named"
    monkeypatch.delenv("BOT_ENV")
    installed.unlink()
    assert chatfiles.settings(chatfiles.ENV)["PC_NAME"] == "mercy"          # a working copy: the .env beside the program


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
    for source in here.glob("*.py"):                                            # girni has the whole folder
        (code / source.name).write_bytes(source.read_bytes())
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
