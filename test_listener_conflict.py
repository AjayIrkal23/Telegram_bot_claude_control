"""A 409 after which `getWebhookInfo` is not answered (contracts 26.2, rule 3): it counts all the same, and a webhook is still found. The real
listener against faketelegram (numbers made small)."""
import asyncio

import pytest
from telegram import Bot

from fakepcs import entry, pcs
from listenrig import HOLD, TOKEN, Rig, alone, run, seed, since, two, until, world  # noqa: F401


async def girni_listens(tg, folder):
    seed(tg, two("girni"))
    rig = Rig(tg, two("girni"), folder).start()
    tg.say("here")
    await until(lambda: rig.listening and rig.done == ["here"])
    return rig


def test_a_409_counts_also_when_get_webhook_info_fails(world):
    """Else this PC goes on listening and takes the chat away from the PC that has just taken it."""
    async def test(tg):
        girni = await girni_listens(tg, world)
        seed(tg, pcs(entry("girni", since=1), entry("mercy", since=2, listened=int(await since(girni)) + 1), me="girni"))
        await until(lambda: tg.listeners)
        tg.swallow("getwebhookinfo")
        async with Bot(TOKEN, base_url=f"{tg.url}/bot") as mercy:
            tg.calm = 0
            await mercy.get_updates(timeout=1, read_timeout=8)      # a Conflict here: girni has asked Telegram again
        assert not tg.lost, "the call did fail"
        await until(lambda: girni.listener.conflicted_at and not girni.listener.unclaimed, what="has judged the 409, HOLD after it came")
        await asyncio.sleep(HOLD)
        assert girni.listener.foreign == [] and not girni.listening, "the chat stays with the PC that took it"
        await girni.end()

    run(test)


@pytest.mark.parametrize("begins", [alone, girni_listens])
def test_a_webhook_is_found_and_told_when_a_later_get_webhook_info_answers(world, begins):
    async def test(tg):
        rig = await begins(tg, world)
        await until(lambda: tg.listeners)
        tg.swallow("getwebhookinfo")
        tg.webhook("https://hooks.example.test/x")
        await until(lambda: rig.listener.status == "webhook" and not rig.listening, what="finds the webhook")
        await until(lambda: any("hooks.example.test" in text for text in tg.texts()), what="tells him")
        assert not tg.lost, "the call did fail"
        await rig.end()

    run(test)
