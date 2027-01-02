"""What the tests of files in the chat stand on: two PCs that take files, and for the files themselves a home folder and a Bot API of the test's
own. No tests in here."""
import asyncio
import json
import traceback
from collections import namedtuple
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

import chatfiles
import files_kept
import files_out_ui
import files_ui
import files_work
import panel
from agent import mark
from fakechat import INFO, Chat
from vpc.common.files import telegram
from vpc.common.protocol import VpcError
from vpc.tests.test_chatfiles_api import TOKEN, FakeApi

MB, GB = 10**6, 10**9
MERCY, GIRNI = "pc.docketrun.in", "pc-girni.docketrun.in"
Disk = namedtuple("Disk", "f_bavail f_frsize")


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
    for name in ("TELEGRAM_BOT_TOKEN", "ALLOWED_USER_IDS", "PC_NAME", "BOT_ENV"):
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


def takes_files(pc, *labels, host=None, up=True, chat_files=None) -> None:
    """A PC that takes files into "From Telegram" and the folders `labels`, and has the app when `host` is given. pc.saved: what has arrived, as
    (label of the folder, name); pc.kept: the questions that its bot remembers; pc.trouble: what goes wrong with the next files."""
    pc.saved, pc.kept, pc.trouble = [], {}, []
    keys = {"in": "From Telegram", **{mark(label): label for label in labels}}

    def receive(file, target):
        if pc.trouble and (error := pc.trouble.pop(0)):
            raise error
        if target not in keys:
            raise RuntimeError(f"{pc.name} takes no files from the chat in that folder.")
        name = chatfiles.called(file)
        if (keys[target], name) in pc.saved:
            name = name.replace(".", " (2).", 1)
        pc.saved.append((keys[target], name))
        return {"name": name, "folder": f"/home/x/Downloads/{keys[target]}", "size": file["size"] or 0}

    def vpc(cmd, args=None):
        if not host:
            raise RuntimeError(f"Docketrun Assist is not running on {pc.name}.")
        return {"host": host, "up": up} if cmd == "page" else chat_files(**args)
    page = {"host": host, "up": up} if host else None
    pc.answers |= {"targets": [{"key": key, "label": label} for key, label in keys.items()], "receive": receive, "vpc": vpc,
                   "keep_files": lambda chat, question: pc.kept.update({question["id"]: json.loads(json.dumps(question))}),
                   "app_page": page, "info": {**pc.answers.get("info", INFO), "vpc": page}}


@pytest.fixture
def pcs(two, monkeypatch, tmp_path):
    """mercy with two folders that he has allowed, and girni."""
    monkeypatch.setattr(files_ui, "GATHER", 0.05)
    monkeypatch.setattr(files_work, "PACE", 0)
    monkeypatch.setattr(files_work, "TELLS", 3)         # a test that leaves Telegram broken still comes to an end
    for module in (panel, files_ui):
        monkeypatch.setattr(module, "AGAIN", (0, 0, 0))
    monkeypatch.setattr(panel, "NOTE", 0)               # a message beside the panel stays, so that the test can read it
    monkeypatch.setattr(chatfiles, "QUESTIONS", tmp_path / "files.json")
    files_ui.UNSAVED.clear()
    files_work.RUNNING.clear()
    files_out_ui.SENDING.clear()
    files_out_ui.LAST.clear()
    files_kept.TURNS.clear()                            # a lock belongs to the loop of one test
    takes_files(two[0], "Downloads", "RLIPL", host=MERCY)
    takes_files(two[1], host=GIRNI)
    return two


def chatting(test):
    """An async test as a plain one; nothing that it has started is left when it ends."""
    def run(pcs):
        async def inside():
            await asyncio.wait_for(test(Chat(), *pcs), 30)
            await idle()
        asyncio.run(inside())
    run.__name__, run.__doc__ = test.__name__, test.__doc__
    return run


async def idle() -> None:
    while panel.TASKS:
        await asyncio.gather(*panel.TASKS, return_exceptions=True)
        await asyncio.sleep(0)                          # since Python 3.12 gather gives no turn to what empties TASKS when all have ended


def beside(chat: Chat) -> list[str]:
    return [chat.text(i) for i in chat.notes()]


def waiting() -> list[dict]:
    return [q for _, q in chatfiles.questions() if q["state"] in ("new", "asked", "busy", "partly")]


def held(pc, op: str, only: str | None = None) -> asyncio.Event:
    """From now on `pc` answers `op` (only: of chat_files this one) when the event is set."""
    gate, real = asyncio.Event(), pc.answers[op]

    async def later(**args):
        if only is None or (args.get("args") or {}).get("do") == only:
            await gate.wait()
        return real(**args) if callable(real) else real
    pc.answers[op] = later
    return gate


@contextmanager
def slow_popups(words: str):
    """The answer to a tap that says `words` is on its way until the event is set."""
    gate, real = asyncio.Event(), panel.Screen.toast

    async def toast(self, text="", alert=False):
        if words in text:
            await gate.wait()
        await real(self, text, alert)
    panel.Screen.toast = toast
    try:
        yield gate
    finally:
        panel.Screen.toast = real


@contextmanager
def no_room(name: str = "keep_files", error: OSError = OSError(28, "No space left on device")):
    """The disk of the PC that listens takes nothing."""
    def full(*args, **kw):
        raise error
    real = getattr(chatfiles, name)
    setattr(chatfiles, name, full)
    try:
        yield
    finally:
        setattr(chatfiles, name, real)


async def stop_bot() -> None:
    for task in list(panel.TASKS):
        task.cancel()
    await idle()


def app_of(chat: Chat):
    """What the bot has after a start: nothing in memory."""
    chat.restart()
    for memory in (files_ui.UNSAVED, files_work.RUNNING, files_out_ui.SENDING, files_out_ui.LAST, files_kept.TURNS):
        memory.clear()
    return SimpleNamespace(bot=chat, chat_data={1: chat.ctx.chat_data})


def goes_to(chat: Chat, pcs) -> SimpleNamespace:
    """A tap that names the other PC moves the chat there (contracts 26.2): its bot hears it, with the copy that it has."""
    swap(pcs)
    return app_of(chat)


def swap(pcs) -> None:
    """The bot of the other PC listens now: it is the one that is `here`, with a memory of its own on its own disk."""
    there, here = (pcs[0], pcs[1]) if pcs[0].here else (pcs[1], pcs[0])
    mine = {q["id"]: q for _, q in chatfiles.questions()}
    here.here = True
    there.kept = mine
    chatfiles.QUESTIONS.write_text(json.dumps({"1": here.kept}))
    panel.STATE = panel.STATE.with_name(f"panel-of-{here.name}.json")          # conftest.py puts it back
