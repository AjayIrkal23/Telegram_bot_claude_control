"""The sum of an upload (contracts 22.6): what is not what was sent never gets a name and never replaces anything."""

import hashlib
import json
import os

from test_agent_core_transfer import DATA, cut_after, file_args, put
from test_agent_core_world import eventually, in_world

from vpc.agent.areas import files, transfers
from vpc.agent.transfersum import BLOCK, Sum

AREAS = {"files": files, "transfers": transfers}


def total(data: bytes) -> str:
    """As contracts 22.6 say it, written once more in the simplest way."""
    blocks = [hashlib.sha256(data[at : at + BLOCK]).digest() for at in range(0, len(data), BLOCK)]
    return hashlib.sha256(b"".join(blocks)).hexdigest()


def test_the_sum_does_not_depend_on_how_the_bytes_come(tmp_path):
    for size in (0, 1, BLOCK - 1, BLOCK, BLOCK + 1, 3 * BLOCK + 5):
        data = os.urandom(size)
        (tmp_path / "x").write_bytes(data)
        by_hand, from_disk = Sum(), Sum()
        for at in range(0, size, 1_000_003):
            by_hand.add(data[at : at + 1_000_003])
        with open(tmp_path / "x", "rb") as file:
            rounds = 0
            while not from_disk.read(file.fileno(), size, 0):  # stops after each piece and goes on
                rounds += 1
        assert by_hand.hex() == from_disk.hex() == total(data) and by_hand.at == size
        assert rounds >= size // (1 << 20) - 1
    # one that is fixed for all time: the page has the same in `sum.test.ts`
    assert total(b"assist" * 1_000_000) == "111434f5f0743fb73e1e59bebfb64b9cdf2ff43c542703d2d26ab14d09d2a146"


async def upload(w, b, name="a.bin", data=DATA, **more):
    answer = await b.req("files.upload", **file_args(w, name, size=len(data), **more))
    assert answer["ok"], answer
    return answer["data"]


@in_world(areas=AREAS)
async def test_the_right_sum_saves_and_a_wrong_one_leaves_nothing(w):
    b = await w.browser(unlocked=True)
    with open(f"{w.dir}/old.bin", "wb") as file:
        file.write(b"his old file")
    before = set(os.listdir(w.dir))
    answer = await upload(w, b, "old.bin", overwrite=True)
    other = DATA[:-1] + bytes([DATA[-1] ^ 1])  # never equal by chance to the random DATA
    status, said = await put(w, f"{answer['url']}?sum={total(other)}", DATA)
    assert status == 422 and said["ok"] is False and said["extra"]["reason"] == "sum"
    with open(f"{w.dir}/old.bin", "rb") as file:
        assert file.read() == b"his old file"  # it was not replaced by the damaged one
    assert set(os.listdir(w.dir)) - {"transfers.json"} == before - {"transfers.json"}
    status, said = await put(
        w, f"{answer['url']}?sum={total(DATA)}", DATA
    )  # the address is good for another try, from 0
    assert (status, said) == (200, {"saved": f"{w.dir}/old.bin"})
    with open(f"{w.dir}/old.bin", "rb") as file:
        assert file.read() == DATA
    assert await _status(w, answer["url"]) == 404


@in_world(areas=AREAS)
async def test_a_page_that_still_counts_sends_the_sum_later(w):
    b = await w.browser(unlocked=True)
    answer = await upload(w, b)
    assert await put(w, f"{answer['url']}?sum=later", DATA) == (200, {"offset": len(DATA)})
    assert not os.path.exists(f"{w.dir}/a.bin")  # all there, but without its name
    status, said = await put(w, f"{answer['url']}?sum={'0' * 64}", b"", len(DATA))
    assert status == 422 and not os.path.exists(f"{w.dir}/a.bin")
    assert await put(w, f"{answer['url']}?sum=later", b"") == (200, {"offset": 0})  # it begins anew
    assert await put(w, f"{answer['url']}?sum=later", DATA) == (200, {"offset": len(DATA)})
    assert await put(w, f"{answer['url']}?sum={total(DATA)}", b"", len(DATA)) == (200, {"saved": f"{w.dir}/a.bin"})
    for wrong in ("x", "0" * 63, "0" * 65, "A" * 64, ""):
        again = await upload(w, b, "b.bin")
        assert (await put(w, f"{again['url']}?sum={wrong}", DATA))[1]["code"] == "bad_args"
        assert not os.path.exists(f"{w.dir}/b.bin")


@in_world(areas=AREAS)
async def test_what_changed_on_the_disk_between_two_tries_is_noticed(w):
    """A PC that lost its power can have zeros where bytes were. What counts is what lies on the disk now."""
    b = await w.browser(unlocked=True)
    answer = await upload(w, b)
    await cut_after(w, f"{answer['url']}?sum=later", 0, DATA[:1_000_000])
    await eventually(lambda: not w.app.transfers._running)
    (part,) = (name for name in os.listdir(w.dir) if name.endswith(".vpc-part"))
    with open(f"{w.dir}/{part}", "r+b") as file:
        file.seek(500_000)
        file.write(bytes(1000))
    w.app.transfers.sums.clear()  # the agent was started anew
    status, said = await put(w, f"{answer['url']}?sum={total(DATA)}", DATA[1_000_000:], 1_000_000)
    assert status == 422 and said["extra"]["reason"] == "sum"
    assert not [name for name in os.listdir(w.dir) if "a.bin" in name]


@in_world(areas=AREAS)
async def test_the_address_of_an_upload_goes_on_without_asking_again(w):
    """After a broken line the page asks the address itself how far it came: that works while the PC is locked too."""
    b = await w.browser(unlocked=True)
    answer = await upload(w, b)
    await cut_after(w, answer["url"], 0, DATA[:700_000])
    await eventually(lambda: not w.app.transfers._running)
    w.root.unlocked.clear()
    w.root.event("locked", sid=b.ready["sid"], reason="idle")
    await b.kind("locked")
    assert (await b.req("files.upload", **file_args(w, "other")))["code"] == "locked"
    assert await put(w, answer["url"], b"") == (200, {"offset": 700_000})
    assert (await put(w, answer["url"], DATA[700_000:], 700_000))[1] == {"saved": f"{w.dir}/a.bin"}
    assert await _status(w, answer["url"]) == 404


async def _status(w, url):
    async with w.http.put(f"http://agent{url}", data=b"", headers={"X-Offset": "0"}) as answer:
        return answer.status


@in_world(areas=AREAS)
async def test_lock_everything_ends_the_addresses_of_uploads_and_twelve_hours_do(w):
    b = await w.browser(unlocked=True)
    first, second = await upload(w, b, "1"), await upload(w, b, "2")
    w.later(12 * 3600 - 5)
    assert await _status(w, first["url"]) == 200
    w.later(10)
    assert await _status(w, second["url"]) == 404
    third = await upload(w, await w.browser(unlocked=True), "3")
    w.root.event("lock_all")
    await eventually(lambda: not w.app.transfers._tokens)
    assert await _status(w, third["url"]) == 404


@in_world(areas=AREAS)
async def test_asking_leaves_no_file_behind(w):
    b = await w.browser(unlocked=True)
    for n in range(30):
        await upload(w, b, f"f{n}")
    assert not [name for name in os.listdir(w.dir) if name.endswith(".vpc-part")]


# as root


class RootDisk:
    """vpc-root's side of an upload: it keeps what comes, and saves when all is there."""

    def __init__(self, w, size):
        self.w, self.size, self.data = w, size, b""
        w.root.streams["stream"] = self.serve
        w.root.answers["stream"] = lambda message: {"offset": len(self.data)}

    async def serve(self, message, reader, writer):
        while len(self.data) < self.size and (piece := await reader.read(100_000)):
            self.data += piece
        told = {"saved": "/etc/x"} if len(self.data) == self.size else {"offset": len(self.data)}
        writer.write(json.dumps({"ok": True, "data": told}).encode() + b"\n")
        await writer.drain()


async def as_root(w, b, name="x"):
    w.root.acts["rfiles.upload"] = {"result": {"token": "T", "offset": 0}}
    answer = await b.signed("rfiles.upload", dir="/etc", name=name, size=len(DATA), mtime=1, overwrite=False)
    assert answer["ok"], answer
    return answer["data"]


@in_world(areas=AREAS)
async def test_an_upload_as_root_is_compared_before_its_last_bytes_leave(w):
    b, disk = await w.browser(unlocked=True), RootDisk(w, len(DATA))
    answer = await as_root(w, b)
    assert set(answer) == {"url", "offset", "id"}
    status, said = await put(w, f"{answer['url']}?sum={total(b'x')}", DATA)
    assert status == 422 and len(disk.data) < len(DATA)  # vpc-root never had all of it, so it has no name
    disk.data = b""
    answer = await as_root(w, b)
    assert await put(w, f"{answer['url']}?sum={total(DATA)}", DATA) == (200, {"saved": "/etc/x", "checked": True})
    assert disk.data == DATA
    disk.data = DATA[:1000]
    answer = await as_root(w, b)  # goes on: the agent has not seen the beginning
    assert (await put(w, f"{answer['url']}?sum={total(DATA)}", DATA[1000:], 1000))[1] == {
        "saved": "/etc/x",
        "checked": False,
    }
    row, *_ = w.app.transfers.book.shown([])
    assert (row["name"], row["folder"], row["state"], row["root"], row["checked"]) == ("x", "/etc", "done", True, False)
