"""rfiles.upload with a sum (contracts 22.6): vpc-root compares what lies on its disk before the file gets its name, also
what an earlier try has brought, which the agent has never seen."""

import pytest

from vpc.common.files import checksum
from vpc.root.verbs import rootfiles, uploadnotes
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Wire
from vpc.tests.test_root_verbs_uploads import DATA, folder  # noqa: F401
from vpc.tests.test_root_verbs_uploads_held import args_of


def total(data: bytes) -> str:
    made = checksum.Sum()
    made.add(data)
    return made.hex()


async def send(it, phone, folder, body: bytes, sum: str | None = None) -> dict:
    """One try: the action, then the stream -> its last line."""
    answer = (await phone.act("rfiles.upload", args_of(folder)))["result"]
    async with Wire(it) as wire:
        first = await wire.ask("stream", sid=phone.sid, token=answer["token"], **({"sum": sum} if sum else {}))
        if not first["ok"]:
            return first
        wire.writer.write(body)
        wire.writer.write_eof()
        return await wire.line()


@scenario
async def test_an_upload_that_goes_on_is_compared_with_what_lies_there(lab, folder):
    async with lab() as it:
        phone = await it.ready()
        assert (await send(it, phone, folder, DATA[:300_000], total(DATA)))["data"] == {"offset": 300_000}
        last = await send(it, phone, folder, DATA[300_000:], total(DATA))
        assert last["data"] == {"saved": str(folder / "up.bin"), "checked": True}
        assert (folder / "up.bin").read_bytes() == DATA


@scenario
async def test_one_that_does_not_fit_is_thrown_away_and_has_no_name(lab, folder):
    async with lab() as it:
        phone = await it.ready()
        await send(it, phone, folder, b"x" * 300_000)  # not what he chose
        last = await send(it, phone, folder, DATA[300_000:], total(DATA))
        assert (last["ok"], last["code"], last["extra"]) == (False, "failed", {"reason": "sum"})
        assert sorted(p.name for p in folder.iterdir()) == ["a.txt", "sub"]
        assert not uploadnotes.of(it.core).parts
        assert (await send(it, phone, folder, DATA, total(DATA)))["data"]["checked"] is True


@scenario
async def test_without_a_sum_nothing_is_compared(lab, folder):
    async with lab() as it:
        phone = await it.ready()
        assert (await send(it, phone, folder, DATA))["data"] == {"saved": str(folder / "up.bin")}


@pytest.mark.parametrize("sum", ["f" * 63, "later", "F" * 64])
@scenario
async def test_that_is_no_sum(lab, folder, sum):
    async with lab() as it:
        phone = await it.ready()
        assert (await send(it, phone, folder, DATA, sum))["code"] == "bad_args"
        assert not (folder / "up.bin").exists()


@scenario
async def test_counting_that_takes_long_goes_on_with_the_next_try(lab, folder, monkeypatch):
    """Else the agent would stop waiting for the answer. What was counted is kept, so it ends."""
    async with lab() as it:
        phone = await it.ready()
        await send(it, phone, folder, DATA[:900_000])
        monkeypatch.setattr(checksum, "PIECE", 100_000)
        monkeypatch.setattr(rootfiles, "ALONG", -1)
        monkeypatch.setattr(rootfiles, "PATIENCE", -1)
        assert (await send(it, phone, folder, DATA[900_000:], total(DATA)))["data"] == {"offset": len(DATA)}
        assert not (folder / "up.bin").exists()
        for _ in range(20):
            last = await send(it, phone, folder, b"", total(DATA))
            if "saved" in last["data"]:
                break
        assert last["data"] == {"saved": str(folder / "up.bin"), "checked": True}


@scenario
async def test_who_did_not_hear_the_answer_is_told_again_that_it_was_compared(lab, folder):
    async with lab() as it:
        phone = await it.ready()
        await send(it, phone, folder, DATA, total(DATA))
        saved = {"saved": str(folder / "up.bin")}
        assert (await send(it, phone, folder, b"", total(DATA)))["data"] == {**saved, "checked": True}
        assert (await send(it, phone, folder, b"", total(b"other")))["data"] == saved
