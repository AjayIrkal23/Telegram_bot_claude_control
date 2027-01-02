"""Docketrun Assist in the panel: the rows on the page of a PC, its status, speed test and paired devices, and what asks twice."""
import asyncio
import time

import panel
import peerway
import vpc_plain
from fakeassist import CHANGING, GIRNI, MERCY, STATUS, assist_on, changed, on_status
from fakechat import Chat, known_as


def both(two, **mercy):
    assist_on(two[0], MERCY, **mercy)
    assist_on(two[1], GIRNI)
    return two


def test_a_pc_without_assist_looks_as_before(two):
    async def run():
        chat = Chat()
        await chat.command("/start")
        await chat.tap("mercy")
        assert not {"Screen", "Terminal", "Open mercy"} & set(chat.labels()) and "Status" in chat.labels()
        await chat.tap("Status")                # the figures of the PC, and where the app comes from
        assert "The app is not set up on mercy." in chat.text() and chat.labels() == ["‹ mercy", "↻ Refresh"]

    asyncio.run(run())


def lists_all(monkeypatch, host: str = MERCY) -> None:
    """The app of `host` lists every PC (peerway.home())."""
    async def home():
        return host

    monkeypatch.setattr(peerway, "home", home)


def test_the_page_of_a_pc_opens_the_app_of_the_pc_that_listens(two, monkeypatch):
    lists_all(monkeypatch)

    async def run():
        both(two)
        chat = Chat()
        await chat.command("/start")
        await chat.tap("mercy")
        at = chat.labels().index("Claude at ~")
        assert chat.labels()[at + 1:at + 5] == ["Open mercy", "Screen", "Terminal", "Status"]
        assert chat.opens("Open mercy") == f"https://{MERCY}/tg/?pc=mercy" and chat.button("Open mercy").api_kwargs == {"style": "success"}
        assert chat.opens("Screen") == f"https://{MERCY}/tg/?pc=mercy&view=screen"
        assert chat.opens("Terminal") == f"https://{MERCY}/tg/?pc=mercy&view=terminal"
        await chat.tap("‹ PCs")
        two[1].here = True                                  # girni takes the tap: the chat has moved to it
        await chat.tap("girni")
        assert chat.opens("Open girni") == f"https://{MERCY}/tg/?pc=girni"        # one page for both

    asyncio.run(run())


def test_while_the_listeners_page_does_not_load_the_other_leads_to_its_own(two, monkeypatch):
    lists_all(monkeypatch)

    async def run():
        both(two, up=False)
        chat = Chat()
        await chat.command("/start")
        await chat.tap("mercy")
        assert "Status" in chat.labels() and not {"Screen", "Terminal", "Open mercy", "Files"} & set(chat.labels())
        await chat.tap("‹ PCs")
        two[1].here = True
        await chat.tap("girni")
        assert chat.opens("Open girni") == f"https://{GIRNI}/tg/?pc=girni"

    asyncio.run(run())


def test_status_shows_the_figures(two):
    async def run():
        watching = [{"label": "Ajay's <phone>", "door": "tg", "since": 0, "screen": True, "terminal": False},
                    {"label": "laptop", "door": "web", "since": 0, "screen": False, "terminal": False}]
        both(two, status={**STATUS, "viewers": watching})
        chat = Chat()
        await on_status(chat)
        text = chat.text()
        assert text.startswith("mercy › Status") and "● Assist on · browser door open" in text
        for line in ("CPU  █░░░░░░░░░  12 %", "RAM  █████░░░░░  14 of 30 GB", "Disk ██████░░░░  61 %", "41 °C", "↓ 205 KB/s", "↑ 29.3 KB/s",
                     "Speed ↓72 ↑50.5 Mbit/s", "Watching now: Ajay's <phone> (screen)"):
            assert line in text, line
        assert "laptop" not in text
        assert chat.labels() == ["Speed test", "Paired devices", "Files", "Lock everything", "Turn off Docketrun Assist", "‹ mercy", "↻ Refresh"]
        assert [cmd for cmd, _ in two[0].asked] == ["status"] and not changed(two[0])

    asyncio.run(run())


def test_status_says_off_no_link_and_missing_figures(two):
    async def run():
        both(two, status={**STATUS, "links": 0, "cpu": None, "temp_c": None, "rx_bps": None, "speed": None, "disk_pct": None})
        chat = Chat()
        await on_status(chat)
        assert "○ Assist on, but without a link to the server: the app does not reach mercy now." in chat.text()
        assert "CPU" not in chat.text() and "Disk" not in chat.text() and "None" not in chat.text() and "Speed ↓" not in chat.text()
        assert "Files" not in chat.labels()
        two[0].app["status"] = {**STATUS, "on": False}
        await chat.tap("Refresh")
        assert "○ Assist off. sudo vpc on at mercy, or by a Claude session there, turns it on." in chat.text()
        assert "Turn off Docketrun Assist" not in chat.labels() and "Lock everything" in chat.labels()

    asyncio.run(run())


def test_an_agent_that_does_not_answer_is_said_and_can_be_tried_again(two):
    async def run():
        both(two)
        two[1].app["status"] = RuntimeError("Docketrun Assist is not running on girni.")
        two[1].here = True
        chat = Chat()
        await on_status(chat, "girni")
        assert "✕ Docketrun Assist is not running on girni." in chat.text() and chat.labels() == ["↻ Try again", "‹ girni"]
        assert chat.text().startswith("girni › Status\n")          # where he is: "‹ girni" must not look as if it led to this page
        two[1].app["status"] = STATUS
        await chat.tap("Try again")
        assert "● Assist on" in chat.text()

    asyncio.run(run())


def test_a_long_name_has_the_row_to_itself_on_the_status_of_a_pc_without_the_app():
    """A phone cuts "‹ workshop-computer-02" beside "↻ Refresh"."""
    info = {"total_gb": 30, "free_gb": 16, "busy": 12, "sessions": 0, "disk_pct": 61}
    rows = vpc_plain.status("workshop-computer-02", info)[1]
    assert [[b.text for b in row] for row in rows] == [["‹ workshop-computer-02"], ["↻ Refresh"]]
    assert [[b.text for b in row] for row in vpc_plain.status("girni", info)[1]] == [["‹ girni", "↻ Refresh"]]


def test_lock_and_off_need_a_second_tap(two):
    async def run():
        both(two)
        chat = Chat()
        await on_status(chat)
        await chat.tap("Lock everything")
        assert "Lock everything on all your PCs? Screens and terminal views end and need the PIN again. Programs go on running." in chat.text()
        assert not changed(two[0]) and not changed(two[1]) and chat.button("Lock everything").api_kwargs == {"style": "danger"}
        await chat.tap("Lock everything")
        assert changed(two[0]) == ["lock_all"] == changed(two[1]) and "✓ Locked: mercy, girni." in chat.text()
        await chat.tap("‹ Status")
        await chat.tap("Turn off Docketrun Assist")
        assert "Turn Docketrun Assist off on mercy?" in chat.text() and "sudo vpc on" in chat.text()
        assert "girni then opens on its own page, which the buttons here lead to." in chat.text() and changed(two[0]) == ["lock_all"]
        await chat.tap("Turn it off")
        assert changed(two[0]) == ["lock_all", "off"] and changed(two[1]) == ["lock_all"]
        assert "○ Docketrun Assist is off on mercy." in chat.text()

    asyncio.run(run())


def test_turning_off_a_pc_whose_page_serves_no_other_says_nothing_of_others(two, monkeypatch):
    lists_all(monkeypatch)

    async def run():
        both(two)
        two[1].here = True                      # mercy's page lists all, so girni's can go without a word about mercy
        chat = Chat()
        await on_status(chat, "girni")
        await chat.tap("Turn off Docketrun Assist")
        assert "Turn Docketrun Assist off on girni?" in chat.text() and "own page" not in chat.text()

    asyncio.run(run())


def test_an_old_or_forged_question_is_asked_again(two):
    async def run():
        both(two)
        known_as("mercy", shared=True)          # others work on it: a speed test is asked first
        chat = Chat()
        await on_status(chat)
        for stale in (int(time.time()) - 61, int(time.time()) + 3600, "junk", "", "9" * 30):
            for data, asks in ((f"vk:mercy:{stale}", "Lock everything on"), (f"vz:mercy:{stale}", "Turn Docketrun Assist off"),
                               (f"vy:mercy:{'a' * 16}:{stale}", "Remove Ajay's phone"), (f"vbd:mercy:{stale}", "Remove all browsers"),
                               (f"vcd:mercy:{stale}", "Close the browser door"), (f"vr:mercy:{stale}", "speed test")):
                if len(data.encode()) > 64:
                    continue
                assert await chat.press(data) == ["That question is old. Here it is again."], data
                assert asks.lower() in chat.text().lower(), data
        assert not changed(two[0]) and not changed(two[1]) and "speed" not in [cmd for cmd, _ in two[0].asked]

    asyncio.run(run())


def test_no_button_changes_a_pc_without_a_question_first(two):
    """Every button of the pages, one tap each: nothing that changes a PC is asked of one."""
    async def run():
        both(two)
        chat = Chat()
        await chat.command("/start")
        await chat.tap("mercy")
        seen, todo = set(), [chat.button("Status").callback_data]
        while todo:
            data = todo.pop()
            if data in seen or data.split(":")[0] in ("vk", "vz", "vy", "vbd", "vcd"):      # the second tap itself
                continue
            seen.add(data)
            await chat.press(data)
            todo += [b.callback_data for b in chat.buttons() if b.callback_data and b.callback_data.startswith("v")]
        assert {data.split(":")[0] for data in seen} >= {"vs", "vq", "vd", "vx", "vb", "vc", "vl", "vo"}
        assert not [cmd for pc in two for cmd, _ in pc.asked if cmd in CHANGING]
        await asyncio.gather(*panel.TASKS)

    asyncio.run(run())
