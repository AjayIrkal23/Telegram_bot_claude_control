"""Paired devices from the chat: listed, told apart, removed after a question."""
import asyncio

from fakeassist import DEVICES, GIRNI, changed, on_status
from fakechat import Chat
from test_vpc_ui import both, lists_all


def test_paired_devices_and_removing_them(two):
    async def run():
        both(two)
        chat = Chat()
        await on_status(chat)
        await chat.tap("Paired devices")
        assert "Ajay's phone · Telegram · " in chat.text() and "Office <laptop> · Chrome on Windows · " in chat.text()
        assert chat.labels() == ["Remove Ajay's phone", "Remove Office <laptop>", "Remove all browsers", "Close the browser door", "‹ Status",
                                 "↻ Refresh"]
        await chat.tap("Remove Ajay's phone")
        assert "Remove Ajay's phone from mercy? It has to be connected again with a code from the PC." in chat.text() and not changed(two[0])
        assert await chat.tap("Remove it") == ["Removed."] and two[0].asked[-2:] == [("remove", {"device": "a" * 16}), ("devices", {})]
        await chat.tap("Remove all browsers")
        assert changed(two[0]) == ["remove"]
        await chat.tap("Remove them")
        assert changed(two[0]) == ["remove", "remove_browsers"]
        await chat.tap("Close the browser door")
        assert changed(two[0]) == ["remove", "remove_browsers"] and "You open it again in the app." in chat.text()
        assert await chat.tap("Close it") == ["Closed for every browser. Open it again in the app."]
        assert changed(two[0]) == ["remove", "remove_browsers", "close_door"]

    asyncio.run(run())


def test_two_devices_with_the_same_name_are_told_apart(two):
    async def run():
        rows = [{**row, "label": "Phone"} for row in DEVICES["rows"]]
        both(two, devices={"browser_door": True, "rows": rows})
        chat = Chat()
        await on_status(chat)
        await chat.tap("Paired devices")
        assert "Phone · Telegram · 2m ago" in chat.text() and "Phone · Chrome on Windows · 3d ago" in chat.text()
        assert chat.labels()[:2] == ["Remove Phone · Telegram 2m", "Remove Phone · browser 3d"]
        await chat.tap("Remove Phone · browser 3d")
        assert "Remove Phone · browser · 3d ago from mercy?" in chat.text()

    asyncio.run(run())


def test_the_devices_of_a_pc_whose_buttons_lead_elsewhere_offer_its_own_page_and_a_closed_door_is_said(two, monkeypatch):
    lists_all(monkeypatch)

    async def run():
        both(two)
        two[1].app["devices"] = {"rows": [], "browser_door": False}
        chat = Chat()
        await on_status(chat)
        await chat.tap("Paired devices")
        assert not [label for label in chat.labels() if "page" in label]        # mercy lists all: its own page is where they lead
        two[1].here = True
        await on_status(chat, "girni")
        await chat.tap("Paired devices")
        assert chat.opens("Open girni's page") == f"https://{GIRNI}/tg/" and "No device is paired." in chat.text()
        assert "○ The browser door is closed." in chat.text()
        assert chat.labels() == ["Open girni's page", "‹ Status", "↻ Refresh"]
        two[1].page["up"] = False
        await chat.tap("Refresh")
        assert chat.labels() == ["‹ Status", "↻ Refresh"]

    asyncio.run(run())


def test_a_device_that_has_gone_is_not_asked_about(two):
    async def run():
        both(two)
        chat = Chat()
        await on_status(chat)
        popups = await chat.press(f"vx:mercy:{'c' * 16}")
        assert popups == ["That device is not paired any more."] and "Paired devices" in chat.text() and not changed(two[0])

    asyncio.run(run())
