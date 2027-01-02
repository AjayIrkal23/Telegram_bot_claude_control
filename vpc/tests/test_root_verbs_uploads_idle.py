"""OPEN-POINTS 27, contracts 22.6: the idle lock leaves uploads as root alone; every lock that somebody asked for ends
them."""

import asyncio

import pytest

from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Wire
from vpc.tests.test_root_verbs_uploads import DATA, folder, put  # noqa: F401
from vpc.tests.test_root_verbs_uploads_held import args_of


async def idle(it) -> None:
    it.pass_time(it.core.config.switches["idle_minutes"] * 60 + 5)
    await asyncio.sleep(1.2)  # the sweep of the core has looked


@scenario
async def test_the_idle_lock_leaves_uploads_alone(lab, folder):
    async with lab() as it:
        phone = await it.ready()
        running = (await phone.act("rfiles.upload", args_of(folder)))["result"]
        waiting = (await phone.act("rfiles.upload", args_of(folder, name="later.bin")))["result"]
        async with Wire(it) as wire:
            await wire.ask("stream", sid=phone.sid, token=running["token"])
            wire.writer.write(DATA[:1000])
            await idle(it)
            await refused(
                phone.act(
                    "rfiles.list", {"path": str(folder), "hidden": False, "sort": "name", "desc": False, "page": 0}
                ),
                "locked",
            )
            assert [event for event in it.events if event["event"] == "locked"] == [
                {"event": "locked", "sid": phone.sid, "reason": "idle"}  # nobody asked for it
            ]
            wire.writer.write(DATA[1000:])
            wire.writer.write_eof()
            assert (await wire.line())["data"] == {"saved": str(folder / "up.bin")}
        async with Wire(it) as wire:  # one that had its address and begins only now
            assert (await wire.ask("stream", sid=phone.sid, token=waiting["token"]))["data"] == {"offset": 0}
            wire.writer.write(DATA)
            assert (await wire.line())["data"] == {"saved": str(folder / "later.bin")}


@pytest.mark.parametrize("how", ["his Lock", "lock all"])
@scenario
async def test_a_lock_that_somebody_asked_for_ends_them(lab, folder, how):
    async with lab() as it:
        phone = await it.ready()
        running = (await phone.act("rfiles.upload", args_of(folder)))["result"]
        waiting = (await phone.act("rfiles.upload", args_of(folder, name="later.bin")))["result"]
        async with Wire(it) as wire:
            await wire.ask("stream", sid=phone.sid, token=running["token"])
            wire.writer.write(DATA[:1000])
            if how == "his Lock":
                await phone.act("auth.lock", {})
                said = [event for event in it.events if event["event"] == "locked"]
                # the reason says nothing about it, so the agent needs the word `asked`
                assert said == [{"event": "locked", "sid": phone.sid, "reason": "expired", "asked": True}]
            else:
                await it.admin("lock_all", root=False)
            try:
                assert await asyncio.wait_for(wire.reader.read(), 5) == b""
            except ConnectionError:
                pass
        async with Wire(it) as wire:
            said = await wire.ask("stream", sid=phone.sid, token=waiting["token"])
            assert said["ok"] is False, said
        assert not (folder / "up.bin").exists() and not (folder / "later.bin").exists()


@scenario
async def test_a_lock_after_the_idle_lock_still_ends_them(lab, folder):
    async with lab() as it:
        phone = await it.ready()
        waiting = (await phone.act("rfiles.upload", args_of(folder)))["result"]
        await idle(it)
        await phone.act("auth.lock", {})
        async with Wire(it) as wire:
            assert (await wire.ask("stream", sid=phone.sid, token=waiting["token"]))["ok"] is False


@scenario
async def test_the_idle_lock_still_ends_downloads(lab, folder):
    async with lab() as it:
        phone = await it.ready()
        answer = (await phone.act("rfiles.download", {"items": [str(folder / "a.txt")]}))["result"]
        await idle(it)
        async with Wire(it) as wire:
            assert (await wire.ask("stream", sid=phone.sid, token=answer["token"]))["ok"] is False


@scenario
async def test_only_who_asked_for_an_upload_may_begin_it_while_locked(lab, folder):
    async with lab() as it:
        phone, other = await it.ready(), await it.ready("laptop", platform="tdesktop")
        waiting = (await phone.act("rfiles.upload", args_of(folder)))["result"]
        await idle(it)
        async with Wire(it) as wire:
            said = await wire.ask("stream", sid=other.sid, token=waiting["token"])
            assert said["code"] == "locked", said
        async with Wire(it) as wire:  # and the ticket is still there for him
            assert (await wire.ask("stream", sid=phone.sid, token=waiting["token"]))["ok"]


@scenario
async def test_asking_for_an_address_does_not_put_the_lock_off(lab, folder):
    async with lab() as it:
        phone = await it.ready()
        most = it.core.config.switches["idle_minutes"] * 60
        it.pass_time(most - 60)
        await phone.act("rfiles.upload", args_of(folder))
        it.pass_time(70)
        await asyncio.sleep(1.2)
        await refused(phone.act("rfiles.upload", args_of(folder)), "locked")
