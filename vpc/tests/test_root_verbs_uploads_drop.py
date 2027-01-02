"""An upload as root that he stops (contracts 22.1): its part goes at once. The agent can neither see nor delete it, so
it asks vpc-root with the op `upload_drop`."""

import pytest

from vpc.root.verbs import uploadnotes
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Wire
from vpc.tests.test_root_verbs_uploads import DATA, folder, put  # noqa: F401
from vpc.tests.test_root_verbs_uploads_held import args_of


def about(folder, **more) -> dict:
    return {key: value for key, value in args_of(folder, **more).items() if key != "overwrite"}


def part(folder):
    return folder / f".up.bin.{len(DATA)}-5.vpc-part"


async def drop(it, sid: str, given: dict) -> dict:
    async with Wire(it) as wire:
        return await wire.ask("upload_drop", sid=sid, about=given)


@scenario
async def test_the_part_of_one_that_waits_goes(lab, folder):
    async with lab() as it:
        phone = await it.ready()
        await put(it, phone, folder, DATA[:1000])
        assert part(folder).exists()
        assert await drop(it, phone.sid, about(folder)) == {"id": 1, "ok": True, "data": True}
        assert not part(folder).exists() and not uploadnotes.of(it.core).parts


@scenario
async def test_one_that_is_still_on_its_way_is_cut_first(lab, folder):
    """The agent has closed its side, but vpc-root may still be writing: the lock on the part would keep it."""
    async with lab() as it:
        phone, other = await it.ready(), await it.ready("laptop", platform="tdesktop")
        answer = (await phone.act("rfiles.upload", args_of(folder)))["result"]
        async with Wire(it) as old:
            await old.ask("stream", sid=phone.sid, token=answer["token"])
            old.writer.write(DATA[:1000])
            await it.settle(lambda: part(folder).exists() and part(folder).stat().st_size == 1000)
            assert (await drop(it, other.sid, about(folder)))["ok"]  # he may stop it on another device
            assert not part(folder).exists() and not (folder / "up.bin").exists()


@scenario
async def test_only_what_an_upload_of_ours_has_left_is_taken(lab, folder):
    async with lab() as it:
        phone = await it.ready()
        part(folder).write_bytes(b"his own")  # no upload of vpc-root wrote it
        assert (await drop(it, phone.sid, about(folder)))["ok"]
        assert part(folder).read_bytes() == b"his own"


@scenario
async def test_not_while_it_is_locked(lab, folder):
    async with lab() as it:
        phone = await it.ready()
        await put(it, phone, folder, DATA[:1000])
        await phone.act("auth.lock", {})
        assert (await drop(it, phone.sid, about(folder)))["code"] == "locked"
        assert part(folder).exists()


@pytest.mark.parametrize(
    "wrong", [{"name": "../x"}, {"dir": "relative"}, {"size": "1"}, {"mtime": None}, {"name": None}]
)
@scenario
async def test_what_names_no_file_is_refused(lab, folder, wrong):
    async with lab() as it:
        phone = await it.ready()
        assert (await drop(it, phone.sid, {**about(folder), **wrong}))["code"] == "bad_args"
