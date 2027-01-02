"""The speed test from the chat: asked first on a shared PC, run once however often it is tapped, told when he has left the page. And what
ends after the chat has moved to another PC draws over nothing."""
import asyncio
from types import SimpleNamespace

import pytest

import panel
from fakeassist import STATUS, changed, on_status
from fakechat import Chat
from test_vpc_ui import both


@pytest.mark.parametrize("job", ["speed", "remove_browsers"])
def test_a_job_that_ends_after_the_chat_has_moved_draws_over_nothing(two, job):
    async def run():
        gate = asyncio.Event()

        async def slow():
            await asyncio.wait_for(gate.wait(), 5)
            return STATUS["speed"] if job == "speed" else True

        both(two, **{job: slow})
        chat = Chat()
        await on_status(chat)
        if job == "speed":
            running = asyncio.create_task(chat.tap("Speed test"))
        else:
            await chat.tap("Paired devices")
            await chat.tap("Remove all browsers")
            running = asyncio.create_task(chat.tap("Remove them"))
        await chat.until(lambda: job in [cmd for cmd, _ in two[0].asked])
        panel.left(SimpleNamespace(bot=chat, chat_data={1: chat.ctx.chat_data}))      # this PC stands by
        stood = chat.text()                                                            # the other PC draws here from now on
        gate.set()
        await running
        await asyncio.gather(*panel.TASKS)
        assert chat.text() == stood
        if job == "speed":
            note, = chat.notes()
            assert "↓72 ↑50.5 Mbit/s" in chat.text(note)
        else:
            assert changed(two[0]) == ["remove_browsers"] and chat.notes() == []

    asyncio.run(run())


def test_the_speed_test_asks_first_on_the_shared_pc_and_runs_once(two):
    async def run():
        gate = asyncio.Event()

        async def testing():
            await asyncio.wait_for(gate.wait(), 5)
            return STATUS["speed"]

        both(two)
        two[1].app["speed"] = testing
        two[1].here = True                              # girni has the chat: its pages are drawn by its own bot
        chat = Chat()
        await on_status(chat, "girni")
        await chat.tap("Speed test")
        assert "uses about 160 MB of the line" in chat.text() and "speed" not in [cmd for cmd, _ in two[1].asked]
        data, panel_id = chat.button("Run it").callback_data, chat.panel_id
        first = asyncio.create_task(chat.press(data))
        await chat.until(lambda: "◐ Testing girni's line, about 25 s" in chat.text())
        second = asyncio.create_task(chat.press(data, panel_id))
        await chat.until(lambda: "Done already." in chat.toasts)          # the button works once; the running test goes on
        gate.set()
        await asyncio.gather(first, second)
        assert [cmd for cmd, _ in two[1].asked].count("speed") == 1 and "↓72 ↑50.5 Mbit/s" in chat.text() and chat.notes() == []
        assert "Used 160 MB" in chat.text() and chat.labels() == ["‹ Status", "↻ Test again"]

    asyncio.run(run())


def test_a_speed_test_that_he_has_left_comes_as_a_note_and_a_busy_line_is_said(two):
    async def run():
        gate = asyncio.Event()

        async def testing():
            await asyncio.wait_for(gate.wait(), 5)
            return STATUS["speed"]

        both(two, speed=testing)
        chat = Chat()
        await on_status(chat)
        running = asyncio.create_task(chat.tap("Speed test"))          # mercy is his own: no question
        await chat.until(lambda: "◐ Testing mercy's line" in chat.text())
        await chat.tap("‹ Status")
        gate.set()
        await running
        note, = chat.notes()
        assert "↓72 ↑50.5 Mbit/s" in chat.text(note) and "● Assist on" in chat.text()
        two[0].app["speed"] = RuntimeError("A speed test is running already.")
        await chat.tap("Speed test")
        assert "✕ A speed test is running already." in chat.text() and "↻ Try again" in chat.labels()

    asyncio.run(run())
