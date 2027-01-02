"""What a line leaves behind when it did not end in the usual way: the notice of a program that crashed or had to be
killed is taken away, and the line of the log still names the device when the app went without a goodbye."""
import asyncio

import pytest
from test_agent_core_changes import area, begin, change_test, fake  # noqa: F401
from test_agent_core_world import eventually
from test_talk_area_world import on_pc, to

from vpc.tests.data.net_dev.dbusfake import Service, private_bus


@pytest.mark.parametrize("how,taken", [("it crashes", [7]), ("it hangs while it lets go", [7]), ("as usual", [])])
def test_the_notice_of_a_program_that_did_not_end_by_itself_is_taken_away(how, taken, tmp_path, monkeypatch):
    with private_bus() as address:                              # never the bus of this PC
        @on_pc(env={"DBUS_SESSION_BUS_ADDRESS": address})
        async def run(pc):
            async with Service(address, "org.freedesktop.Notifications", {}) as desktop:
                ws = await pc.line()
                for number in (6, 7):                           # each new notice has a new number
                    await to(ws, t="say", kind=3, message={"t": "notice", "id": number})
                if how == "it crashes":
                    await to(ws, t="die")
                else:
                    if how == "it hangs while it lets go":
                        await to(ws, t="deaf")
                        await eventually(lambda: [one for one in pc.heard(0) if one["t"] == "deaf"])
                    await ws.close()
                await pc.over(1)
                if taken:
                    await eventually(lambda: desktop.calls)
                await asyncio.sleep(0.3)
                assert [(member, body) for _, member, body, _ in desktop.calls] == [
                    ("CloseNotification", [number]) for number in taken]
        run(tmp_path, monkeypatch)


def sid_of(lines, ev):
    return next(one for one in lines if one["ev"] == ev).get("sid")


@on_pc()
async def test_the_log_names_the_device_when_the_app_just_goes(pc):
    await pc.line()
    await pc.b.ws.close()                       # the app's main socket goes first, as when the app is closed
    await eventually(lambda: pc.events("talk_close"))
    lines = pc.w.root.lines()
    assert sid_of(lines, "talk_close") and sid_of(lines, "talk_close") == sid_of(lines, "talk_open")


@change_test
async def test_a_change_that_failed_after_the_app_went_is_still_told_to_the_chat(w):
    """Without a `sid` on that line vpc-root says it in the chat (contracts 16): that stays."""
    browser = await w.browser(unlocked=True)
    fake.broken["apply"] = 1
    await begin(browser)
    await browser.ws.close()
    await asyncio.sleep(0.2)
    w.later(1)
    await eventually(lambda: any(one["ev"] == "change_reverted" for one in w.root.lines()))
    assert sid_of(w.root.lines(), "change_reverted") is None
