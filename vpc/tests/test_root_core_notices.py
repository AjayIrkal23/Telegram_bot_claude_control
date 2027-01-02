"""What stands in his chat, and what does not."""

import asyncio
import json

import pytest

from vpc.root import notices as module
from vpc.root.main import code_hash, compare_code
from vpc.tests.fixtures.rootdevices import OWNER, PIN, TOKEN  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401


@scenario
async def test_no_message_for_a_start_or_an_action_and_one_for_a_new_device(lab):
    async with lab() as it:
        phone = await it.ready("Ajay's <phone>")
        await phone.act("vpc.audit", {"limit": 1})
        await phone.act("vpc.lock_all")
        await it.op("log", sid=phone.sid, ev="use", detail={"act": "files.mkdir", "args": {"path": "/x"}})
        await it.settle(lambda: it.telegram.calls)
        await asyncio.sleep(0.2)
        assert it.telegram.calls == [
            (
                "sendMessage",
                {
                    "chat_id": OWNER,
                    "parse_mode": "HTML",
                    "protect_content": True,
                    "disable_notification": False,
                    "text": "<b>mercy</b>\nNew device: Ajay&#x27;s &lt;phone&gt; (android) can now control mercy.",
                    "reply_markup": {
                        "inline_keyboard": [
                            [
                                {"text": "OK", "callback_data": "k"},
                                {"text": "Lock everything", "callback_data": "vpc:lock:mercy"},
                            ]
                        ]
                    },
                },
            )
        ]


@scenario
async def test_long_buttons_stand_one_below_the_other(lab):
    """A phone cuts two long labels of one row."""
    async with lab() as it:
        it.core.notices.guessing()
        await it.settle(lambda: it.telegram.calls)
        rows = it.telegram.calls[0][1]["reply_markup"]["inline_keyboard"]
        assert [[button["text"] for button in row] for row in rows] == [
            ["Web login"], ["Switch the password off"], ["Close the browser door"], ["OK", "Lock everything"]]


@scenario
async def test_a_connected_browser_comes_with_a_button_that_removes_it(lab):
    async with lab() as it:
        it.core.notices.web_added("Chrome on Windows", "0123456789abcdef")
        await it.settle(lambda: it.telegram.calls)
        body = it.telegram.calls[0][1]
        assert body["text"].endswith("Chrome on Windows is connected.")
        assert body["reply_markup"]["inline_keyboard"][0] == [
            {"text": "Remove", "callback_data": "vpc:remove:mercy:0123456789abcdef"}
        ]


def test_the_mark_of_a_pc_is_that_of_the_bots_views():
    """views.tag: the name when it fits into the data of a button, else agent.mark of it."""
    assert module.tag("mercy") == "mercy" and module.tag("a:b") == "dcea6d9ccd"
    assert module.tag("a-very-long-name") != "a-very-long-name" and len(module.tag("a-very-long-name")) == 10


@scenario
async def test_wrong_pins_are_told_with_sound_and_a_change_that_went_back_without(lab):
    async with lab() as it:
        phone = await it.ready()
        for number in range(5):
            await refused(phone.unlock(pin="999111"), "wrong_pin" if number < 4 else "locked_out")
        await it.op("log", ev="change_reverted", detail={"what": "Text size"})  # by itself
        await it.op("log", sid=phone.sid, ev="change_reverted", detail={"what": "Displays"})  # by his own tap
        await it.op("log", ev="change_reverted", detail={"what": "Bluetooth", "code": "failed"})
        await it.settle(lambda: len(it.telegram.calls) == 4)
        await asyncio.sleep(0.1)
        said = [(body["text"].split("\n", 1)[1], body["disable_notification"]) for _, body in it.telegram.calls[1:]]
        assert said == [
            ("5 wrong PINs from phone; it waits 15 minutes.", False),
            ("Text size on mercy went back after 60\u00a0s.", True),
            ("Bluetooth on mercy could not be put back. Look at it.", True),
        ]


@scenario
async def test_a_message_waits_for_the_network_and_the_token_is_never_written_down(lab, capfd):
    async with lab() as it:
        it.core.notices.api.waits = (0.01, 0.01, 0.01)
        it.telegram.fail = [500, 502]
        it.core.notices.say("one")
        await it.settle(lambda: it.telegram.texts() == ["<b>mercy</b>\none"])
        it.telegram.fail = [400]  # refused: not sent again
        it.core.notices.say("two")
        it.core.notices.say("three")
        await it.settle(lambda: len(it.telegram.texts()) == 2)
        assert it.telegram.texts()[1].endswith("three")
        it.core.notices.api.config.bot_api = "http://127.0.0.1:1"  # nobody is there
        it.core.notices.say("four")
        err = ""
        for _ in range(100):
            err += capfd.readouterr().err
            if "status 0" in err:
                break
            await asyncio.sleep(0.02)
        assert "waits for Telegram" in err and TOKEN not in err and "secret" not in err
        kept = json.loads(it.core.store.path("state").read_bytes())["chat"]
        assert [note["payload"]["text"] for note in kept] == ["<b>mercy</b>\nfour"]  # not given up


@scenario
async def test_forwarded_notifications_are_few_silent_and_only_his(lab):
    async with lab() as it:
        for number in range(20):
            await it.op("forward", app="Mail", title=f"<i>{number}</i>", body="text")
        await refused(it.op("forward", app="Mail", title="21", body=""), "busy")
        await it.settle(lambda: len(it.telegram.calls) == 20)
        assert it.telegram.calls[0][1]["text"] == "<b>mercy</b>\nMail: &lt;i&gt;0&lt;/i&gt;\ntext"
        assert it.telegram.calls[0][1]["disable_notification"] is True
    async with lab(shared=True) as it:
        await refused(it.op("forward", app="Mail", title="x", body=""), "refused")


@scenario
async def test_changed_code_is_told_once(lab, tmp_path):
    async with lab() as it:
        code = tmp_path / "opt"
        (code / "vpc" / "__pycache__").mkdir(parents=True)
        (code / "vpc" / "a.py").write_text("1")
        await compare_code(it.core, code)  # the first start: nothing to compare with
        (code / "vpc" / "__pycache__" / "a.pyc").write_text("x")
        await compare_code(it.core, code)
        assert it.telegram.calls == []
        (code / "vpc" / "a.py").write_text("2")
        await compare_code(it.core, code)
        await compare_code(it.core, code)
        await it.settle(lambda: it.telegram.calls)
        await asyncio.sleep(0.1)
        assert it.telegram.texts() == ["<b>mercy</b>\nThe code of Docketrun Assist on mercy changed."]


@pytest.mark.parametrize(
    "change",
    [
        lambda f: (f / "b").write_text("x"),
        lambda f: (f / "a").rename(f / "c"),
        lambda f: (f / "l").symlink_to("/etc/passwd"),
        lambda f: (f / "a").unlink(),
    ],
)
def test_the_hash_over_the_code_sees_names_links_and_bytes(tmp_path, change):
    (tmp_path / "a").write_text("1")
    before = code_hash(tmp_path)
    assert before == code_hash(tmp_path)
    change(tmp_path)
    assert code_hash(tmp_path) != before


@scenario
async def test_damaged_notes_are_told(lab):
    async with lab() as it:
        await it.ready()
        await it.settle(lambda: it.telegram.calls)
        it.telegram.calls.clear()
        await it.__aexit__()
        it.core.store.path("state").write_text("{")
        await it.__aenter__()
        await it.settle(lambda: it.telegram.calls)
        assert "state" in it.telegram.texts()[0] and "sudo vpc on" in it.telegram.texts()[0]
        assert (await it.admin("status"))["on"] is False
        assert json.loads(json.dumps(it.audit("start")[-1]["detail"])) == {"broken": "state"}
        await it.admin("on")
        await it.admin("pin", new_pin=PIN)
        assert (await it.admin("status"))["on"] is True
