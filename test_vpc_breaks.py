"""Docketrun Assist in the chat when something goes wrong: the same tap twice, a PC that answers late or never, a popup that Telegram takes
no more."""
import asyncio
import json

import pytest
from telegram import InlineKeyboardButton as Btn
from telegram.error import BadRequest

import agent
import panel
from fakeassist import GIRNI, MERCY, assist_on, changed, on_status
from fakechat import Chat
from marks import MARKS

DEVICE = "a" * 16
LATE = "Docketrun Assist on mercy did not answer in time."


def both(two, **mercy):
    assist_on(two[0], MERCY, **mercy)
    assist_on(two[1], GIRNI)
    return two


async def idle():
    while panel.TASKS:
        await asyncio.gather(*panel.TASKS, return_exceptions=True)
        await asyncio.sleep(0)


def removes_once():
    """As the agent does it: a device that is gone is not paired."""
    gone = set()

    async def remove(device):
        if device in gone:
            raise RuntimeError("This device is not paired.")
        gone.add(device)
        await asyncio.sleep(0.02)
        return True
    return remove


@pytest.mark.parametrize("where", ["page", "message"])
def test_a_removal_tapped_twice_is_one_removal(two, where):
    async def run():
        both(two, remove=removes_once())
        chat = Chat()
        await on_status(chat)
        root = chat.root_says("mercy\nphone is connected.", Btn("Remove", callback_data=f"vpc:remove:mercy:{DEVICE}"))
        if where == "page":
            data, at = f"vy:mercy:{DEVICE}:{MARKS.new('vy', 'mercy', DEVICE)}", None
        else:
            data, at = f"vpc:remove:mercy:{DEVICE}", root
        popups = await asyncio.gather(chat.press(data, at), chat.press(data, at))
        await idle()
        assert changed(two[0]) == ["remove"] and "not paired" not in str(popups) + chat.text() + chat.text(root)
        assert len(chat.notes()) == 1                                       # the message of vpc-root itself
        if where == "page":
            assert "Paired devices" in chat.text() and ["Done already."] in popups
        else:
            assert popups == [["Removed."]] * 2 and "Removed." in chat.text(root)

    asyncio.run(run())


def test_the_same_change_on_both_pcs_at_once_reaches_both(two):
    """Joining a double tap must not take the one PC for the other: the chat moves to girni while mercy still turns off."""
    async def run():
        both(two)
        for pc in two:
            pc.app["off"] = lambda: asyncio.sleep(0.05, True)
        chat = Chat()
        await on_status(chat)
        first = asyncio.create_task(chat.press(f"vz:mercy:{MARKS.new('vz', 'mercy')}"))
        await chat.until(lambda: changed(two[0]) == ["off"])
        two[1].here = True
        await chat.press(f"vz:girni:{MARKS.new('vz', 'girni')}")
        await first
        assert changed(two[0]) == ["off"] == changed(two[1])

    asyncio.run(run())


@pytest.mark.parametrize("kind, parts, cmd, button", [("vz", (), "off", "Turn it off"), ("vcd", (), "close_door", "Close it"),
                                                      ("vbd", (), "remove_browsers", "Remove them"),
                                                      ("vy", (DEVICE,), "remove", "Remove it")])
def test_a_change_that_fails_after_he_has_gone_elsewhere_is_told(two, kind, parts, cmd, button):
    """He has confirmed it and left: without a word he takes it for done, and the PC stays open."""
    async def run():
        gate = asyncio.Event()

        async def never(**_):
            await gate.wait()
            raise RuntimeError(LATE)

        both(two, **{cmd: never})
        chat = Chat()
        await on_status(chat)
        tap = asyncio.create_task(chat.press(":".join([kind, "mercy", *parts, MARKS.new(kind, "mercy", *parts)])))
        await chat.until(lambda: changed(two[0]) == [cmd])
        await chat.press("h")
        gate.set()
        await tap
        await idle()
        assert "Your PCs" in chat.text()                                   # where he is stays as it is
        note, = chat.notes()
        assert chat.text(note).startswith("mercy") and button in chat.text(note) and LATE in chat.text(note)

    asyncio.run(run())


@pytest.mark.parametrize("data, answers, said", [
    ("vpc:lock:mercy", {}, "Locked: mercy, girni."),
    (f"vpc:remove:mercy:{DEVICE}", {"remove": RuntimeError("<" + LATE)}, "<" + LATE),
    ("vpc:deny:nobody:r1", {}, "That PC is not in your list any more."),
    ("vpc:deny:mercy", {}, "That button is from before.")])
def test_what_a_popup_can_no_longer_say_comes_as_a_message(two, data, answers, said):
    """Telegram takes the answer to a tap for some seconds only. A PC that is off needs more, and he would not know whether it is locked."""
    async def run():
        both(two, **answers)
        chat = Chat()
        await on_status(chat)
        root = chat.root_says("mercy\nNew device", Btn("x", callback_data=data))
        chat.fail["answer"] = [BadRequest("Query is too old and response timeout expired or query id is invalid")]
        assert await chat.press(data, root) == []
        assert [chat.text(i) for i in chat.notes() if i != root] == [said] and chat.labels(root) == ["x", "OK"]

    asyncio.run(run())


def test_off_does_not_wait_silently_for_the_other_pc(two, monkeypatch):
    """The question looks for a page of the other PC first. While that one is asleep the panel said nothing."""
    monkeypatch.setattr(panel, "SOON", 0.01)

    async def run():
        both(two)
        gate = asyncio.Event()

        async def asleep():
            await gate.wait()
            return {"host": GIRNI, "up": True}

        two[1].answers["app_page"] = asleep
        chat = Chat()
        await on_status(chat)
        tap = asyncio.create_task(chat.tap("Turn off Docketrun Assist"))
        await chat.until(lambda: "◐" in chat.text())
        gate.set()
        await tap
        assert "Turn Docketrun Assist off on mercy?" in chat.text() and "girni then opens on its own page" in chat.text()

    asyncio.run(run())


def test_an_agent_that_answers_too_late_is_not_called_gone(tmp_path, monkeypatch):
    """It runs, and may still lock or turn off: "is not running" would be wrong about both."""
    async def run():
        monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
        monkeypatch.setitem(agent.APP_WAIT, "off", 0.05)
        monkeypatch.setattr(agent.chatfiles, "pc_name", lambda: "mercy")
        (tmp_path / "vpc").mkdir()
        got, done = asyncio.Queue(), asyncio.Event()

        async def serve(reader, writer):
            got.put_nowait(json.loads(await reader.readline()))
            await done.wait()
            writer.close()

        with pytest.raises(RuntimeError, match="is not running on mercy"):
            await agent.vpc("off")
        server = await asyncio.start_unix_server(serve, str(tmp_path / "vpc/ctl.sock"))
        with pytest.raises(RuntimeError) as late:
            await agent.vpc("off")
        assert str(late.value) == LATE and await asyncio.wait_for(got.get(), 5) == {"cmd": "off", "args": {}}
        done.set()
        server.close()

    asyncio.run(run())
