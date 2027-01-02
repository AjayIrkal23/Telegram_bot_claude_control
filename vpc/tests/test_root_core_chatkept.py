"""A message of the chat until Telegram has it (contracts 16): on the disk before the first try, tried for as long as
the network takes, also after a restart, and given up only when Telegram refuses it for good."""
import asyncio
import json
import time

from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401

NOBODY = "http://127.0.0.1:1"


def waiting(it) -> list[dict]:
    return json.loads(it.core.store.path("state").read_bytes()).get("chat", [])


def texts(notes: list[dict]) -> list[str]:
    return [note["payload"]["text"].split("\n", 1)[1] for note in notes]


@scenario
async def test_what_telegram_has_not_taken_goes_out_after_a_restart_and_only_once(lab):
    async with lab() as it:
        it.core.notices.api.waits = (0.01,)
        it.core.notices.api.config.bot_api = NOBODY
        it.core.notices.say("one")
        assert texts(waiting(it)) == ["one"]                    # before the first try
        await asyncio.sleep(0.1)
        await it.again()                                        # the settings are read again: Telegram is there
        await it.settle(lambda: it.telegram.texts() == ["<b>mercy</b>\none"] and not waiting(it))
        await it.again()
        await asyncio.sleep(0.2)
        assert it.telegram.texts() == ["<b>mercy</b>\none"]


@scenario
async def test_one_that_waits_holds_up_no_other(lab):
    async with lab() as it:
        it.core.notices.api.waits = (60,)
        it.telegram.fail = [502]
        it.core.notices.say("one")
        it.core.notices.say("two")
        await it.settle(lambda: it.telegram.texts() == ["<b>mercy</b>\ntwo"], 3)
        assert texts(waiting(it)) == ["one"]


@scenario
async def test_one_that_comes_more_than_ten_minutes_late_says_when_it_was(lab):
    async with lab() as it:
        it.core.notices.api.config.bot_api = NOBODY
        it.core.notices.say("one")
        at = time.strftime("%H:%M", time.localtime(waiting(it)[0]["at"]))
        it.pass_time(700)
        await it.again()
        await it.settle(lambda: it.telegram.calls)
        assert it.telegram.texts() == [f"<b>mercy</b>\nAt {at}: one"]


@scenario
async def test_only_what_telegram_refuses_for_good_is_given_up(lab, capfd):
    async with lab() as it:
        it.core.notices.api.waits = (0.01,)
        it.telegram.fail = [429, 500, 403]
        it.core.notices.say("one")
        await it.settle(lambda: not it.telegram.fail and not waiting(it))
        assert it.telegram.texts() == [] and "status 403" in capfd.readouterr().err


@scenario
async def test_fifty_wait_at_most_and_the_oldest_silent_ones_go_first(lab):
    async with lab() as it:
        it.core.notices.api.waits = (60,)
        it.core.notices.api.config.bot_api = NOBODY
        it.core.notices.say("quiet 0", silent=True)
        for number in range(48):
            it.core.notices.say(f"loud {number}")
        it.core.notices.say("quiet 1", silent=True)
        it.core.notices.say("loud 48")
        kept = texts(waiting(it))
        assert len(kept) == 50 and "quiet 0" not in kept and {"quiet 1", "loud 0", "loud 48"} <= set(kept)
        it.core.notices.say("loud 49")
        assert "quiet 1" not in texts(waiting(it)) and "loud 0" in texts(waiting(it))
        it.core.notices.say("loud 50")                          # no silent one left: the oldest goes
        assert "loud 0" not in texts(waiting(it)) and len(waiting(it)) == 50


@scenario
async def test_what_waited_goes_to_nobody_who_is_no_owner_any_more(lab):
    async with lab() as it:
        it.core.notices.api.config.bot_api = NOBODY
        it.core.notices.say("one")
        it.settings["owner_ids"] = [1]
        await it.again()
        await it.settle(lambda: not waiting(it))
        assert it.telegram.calls == []
