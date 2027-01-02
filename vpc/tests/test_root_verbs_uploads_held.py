"""rfiles.upload over time and at once: how long an address holds (contracts 22.6), the same file asked for again while
the old body still seems to be on its way, and a step on the disk that is cut twice."""

import asyncio
import threading

import pytest

from vpc.root.verbs import rootfiles
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Wire
from vpc.tests.test_root_verbs_uploads import DATA, folder, put  # noqa: F401


def args_of(folder, **more) -> dict:
    return {"dir": str(folder), "name": "up.bin", "size": len(DATA), "mtime": 5, "overwrite": False, **more}


@pytest.mark.parametrize("hours, taken", [(11, True), (13, False)])
@scenario
async def test_an_address_holds_for_twelve_hours(lab, folder, hours, taken):
    """An upload may wait in its queue: the files were chosen already."""
    async with lab() as it:
        phone = await it.ready()
        answer = (await phone.act("rfiles.upload", args_of(folder)))["result"]
        it.pass_time(hours * 3600)
        await asyncio.sleep(1.2)  # the sweep of the core has looked
        await phone.unlock()
        async with Wire(it) as wire:
            first = await wire.ask("stream", sid=phone.sid, token=answer["token"])
            assert first["ok"] is taken, first
            assert first.get("data") == {"offset": 0} if taken else first["code"] == "not_found"


@scenario
async def test_asking_again_takes_over_from_a_body_that_only_seems_to_live(lab, folder):
    """A phone that changes from Wi-Fi to mobile data leaves its old connection open for a while."""
    async with lab() as it:
        phone, other = await it.ready(), await it.ready("laptop", platform="tdesktop")
        answer = (await phone.act("rfiles.upload", args_of(folder)))["result"]
        part = folder / f".up.bin.{len(DATA)}-5.vpc-part"
        async with Wire(it) as old:
            await old.ask("stream", sid=phone.sid, token=answer["token"])
            old.writer.write(DATA[:1000])
            await it.settle(lambda: part.exists() and part.stat().st_size == 1000)
            await refused(other.act("rfiles.upload", args_of(folder)), "busy")  # another device takes nothing over
            again, last = await put(it, phone, folder)
            assert again["offset"] == 1000 and last["data"] == {"saved": str(folder / "up.bin")}
            assert (folder / "up.bin").read_bytes() == DATA
            try:
                assert await asyncio.wait_for(old.reader.read(), 5) == b""  # the old one was cut
            except ConnectionError:
                pass


@scenario
async def test_a_step_on_the_disk_is_waited_for_however_often_it_is_cut():
    """Else its file is closed under it, and its next write can go into another file with the same number."""
    go, done = threading.Event(), []

    def work():
        assert go.wait(20)
        done.append(True)

    task = asyncio.ensure_future(rootfiles._whole(work))
    for _ in range(2):  # the lock, and then he asks again
        await asyncio.sleep(0.05)
        task.cancel()
    await asyncio.sleep(0.05)
    assert not task.done()
    go.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert done == [True]
