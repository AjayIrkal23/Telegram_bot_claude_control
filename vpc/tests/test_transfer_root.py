"""Files of root, the agent's half against the real vpc-root (contracts 8): the other tests of the agent have a stand-in,
which takes whatever it is given."""

import asyncio
from types import SimpleNamespace

import pytest

from vpc.agent.rootclient import RootClient
from vpc.agent.roottransfer import receive, send_on
from vpc.common.files import checksum
from vpc.common.protocol import VpcError
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.test_root_verbs_uploads import DATA, folder  # noqa: F401
from vpc.tests.test_root_verbs_uploads_held import args_of


async def body(data, piece=70_000):
    for at in range(0, len(data), piece):
        yield data[at : at + piece]


async def begin(it, phone, act, args):
    """The signed action, as the agent hands it on -> (its connection, the token, the answer)."""
    answer = (await phone.act(act, args))["result"]
    token = SimpleNamespace(ctx=SimpleNamespace(sid=phone.sid), root=answer["token"])
    return RootClient(it.settings["root_socket"], None, None, None), token, answer


@scenario
async def test_up_in_two_goes_and_down_again(lab, folder):  # noqa: F811
    async with lab() as it:
        phone, target = await it.ready(), str(folder / "up.bin")
        root, token, answer = await begin(it, phone, "rfiles.upload", args_of(folder))
        assert await send_on(root, token, 0, body(DATA[:100_000])) == {"offset": 100_000}
        root, token, answer = await begin(it, phone, "rfiles.upload", args_of(folder))
        assert answer["offset"] == 100_000
        assert await send_on(root, token, 100_000, body(DATA[100_000:])) == {"saved": target}
        for items, whole in (([target], True), ([str(folder)], False)):
            root, token, answer = await begin(it, phone, "rfiles.download", {"items": items})
            size, writer, _ = await receive(root, token)
            got = []

            async def write(data, got=got):
                got.append(bytes(data))

            await writer(write)
            if whole:
                assert size == len(DATA) and b"".join(got) == DATA
            else:  # a zip, out of its pieces and with its end
                assert size is None and b"".join(got)[:2] == b"PK" and b"".join(got)[-22:-18] == b"PK\5\6"


@scenario
async def test_the_file_is_saved_and_the_agent_did_not_hear_it(lab, folder):  # noqa: F811
    async with lab() as it:
        phone, target = await it.ready(), folder / "up.bin"
        root, token, _ = await begin(it, phone, "rfiles.upload", args_of(folder))
        sending = asyncio.ensure_future(send_on(root, token, 0, body(DATA)))
        await it.settle(target.exists)
        sending.cancel()
        root, token, answer = await begin(it, phone, "rfiles.upload", args_of(folder))
        assert answer["offset"] == len(DATA)
        assert await send_on(root, token, len(DATA), body(b"")) == {"saved": str(target)}
        assert target.read_bytes() == DATA


@scenario
async def test_the_sum_goes_to_vpc_root_which_has_the_whole_file(lab, folder):  # noqa: F811
    async with lab() as it:
        phone, sum = await it.ready(), checksum.Sum()
        sum.add(DATA)
        root, token, _ = await begin(it, phone, "rfiles.upload", args_of(folder))
        assert await send_on(root, token, 0, body(b"x" * 100_000)) == {"offset": 100_000}  # not what he chose
        root, token, _ = await begin(it, phone, "rfiles.upload", args_of(folder))
        with pytest.raises(VpcError) as refused:
            await send_on(root, token, 100_000, body(DATA[100_000:]), sum.hex())
        assert refused.value.extra == {"reason": "sum"} and not (folder / "up.bin").exists()


@scenario
async def test_lock_everything_in_the_middle(lab, folder):  # noqa: F811
    async with lab() as it:
        phone = await it.ready()
        root, token, _ = await begin(it, phone, "rfiles.upload", args_of(folder))

        async def pieces():
            yield DATA[:50_000]
            await it.admin("lock_all", root=False)
            await asyncio.sleep(0.2)
            yield DATA[50_000:]

        with pytest.raises(VpcError):
            await asyncio.wait_for(send_on(root, token, 0, pieces()), 10)
        assert not (folder / "up.bin").exists()
