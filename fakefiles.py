"""Two PCs that take files, for the tests of files in the chat. No tests in here."""
import asyncio
import json
from types import SimpleNamespace

import pytest

import chatfiles
import files_ui
import panel
from agent import mark
from fakechat import Chat

MB = 10**6
MERCY, GIRNI = "pc.docketrun.in", "pc-girni.docketrun.in"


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
    pc.answers |= {"targets": [{"key": key, "label": label} for key, label in keys.items()], "receive": receive, "vpc": vpc,
                   "keep_files": lambda chat, question: pc.kept.update({question["id"]: json.loads(json.dumps(question))}),
                   "kept_files": lambda chat, question: pc.kept.get(question)}


@pytest.fixture
def pcs(two, monkeypatch, tmp_path):
    """mercy with two folders that he has allowed, and girni."""
    monkeypatch.setattr(files_ui, "GATHER", 0.05)
    monkeypatch.setattr(files_ui, "PACE", 0)
    for module in (panel, files_ui):
        monkeypatch.setattr(module, "AGAIN", (0, 0, 0))
    monkeypatch.setattr(panel, "NOTE", 0)               # a message beside the panel stays, so that the test can read it
    monkeypatch.setattr(chatfiles, "QUESTIONS", tmp_path / "files.json")
    files_ui.UNSAVED.clear()
    files_ui.RUNNING.clear()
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


def beside(chat: Chat) -> list[str]:
    return [chat.text(i) for i in chat.notes()]


def waiting() -> list[dict]:
    return [q for _, q in chatfiles.questions() if q["state"] in ("new", "asked", "busy", "partly")]


def app_of(chat: Chat):
    """What the bot has after a start: nothing in memory."""
    chat.restart()
    files_ui.RUNNING.clear()
    return SimpleNamespace(bot=chat, chat_data={1: chat.ctx.chat_data})


def swap(pcs) -> None:
    """The bot of the other PC listens now: it is the one that is `here`, with a memory of its own on its own disk."""
    for pc in pcs:
        pc.here = not pc.here
    mine = {q["id"]: q for _, q in chatfiles.questions()}
    here, there = (pcs[0], pcs[1]) if pcs[0].here else (pcs[1], pcs[0])
    there.kept = mine
    chatfiles.QUESTIONS.write_text(json.dumps({"1": here.kept}))
    panel.STATE = panel.STATE.with_name(f"panel-of-{here.name}.json")          # conftest.py puts it back
