"""The agent's half of an upload as root (contracts 22.1, 22.6): vpc-root gets the sum, and hears of a Stop, because
only it can compare what an earlier try has brought, and delete the part."""

import json

from test_agent_core_transfer import DATA, put
from test_agent_core_world import in_world
from test_transfer_sum import as_root, total

from vpc.agent.areas import files, transfers
from vpc.agent.context import VpcError

AREAS = {"files": files, "transfers": transfers}


def root_disk(w, have: int, said: dict) -> None:
    """vpc-root has `have` bytes already, takes what comes and then says `said`."""

    async def serve(message, reader, writer):
        while await reader.read(100_000):
            pass
        writer.write(json.dumps({"ok": True, "data": said}).encode() + b"\n")
        await writer.drain()

    w.root.streams["stream"] = serve
    w.root.answers["stream"] = {"offset": have}


@in_world(areas=AREAS)
async def test_vpc_root_is_told_the_sum_and_the_page_what_it_found(w):
    b = await w.browser(unlocked=True)
    root_disk(w, 1000, {"saved": "/etc/x", "checked": True})
    answer = await as_root(w, b)
    said = (await put(w, f"{answer['url']}?sum={total(DATA)}", DATA[1000:], 1000))[1]
    assert said == {"saved": "/etc/x", "checked": True}
    assert w.root.of("stream")[0]["sum"] == total(DATA)
    assert w.app.transfers.book.shown([])[0]["checked"] is True


@in_world(areas=AREAS)
async def test_a_page_that_is_still_counting_gives_no_sum(w):
    b = await w.browser(unlocked=True)
    root_disk(w, 0, {"offset": len(DATA)})
    answer = await as_root(w, b)
    await put(w, f"{answer['url']}?sum=later", DATA)
    assert "sum" not in w.root.of("stream")[0]


@in_world(areas=AREAS)
async def test_a_damaged_file_leaves_no_part_as_root_either(w):
    """The agent holds the last piece back, so what came before it would stay for a day (contracts 22.6)."""
    b = await w.browser(unlocked=True)
    root_disk(w, 0, {"offset": 0})
    answer = await as_root(w, b)
    assert (await put(w, f"{answer['url']}?sum={total(b'x')}", DATA))[0] == 422
    (call,) = w.root.of("upload_drop")
    assert call["about"]["name"] == "x"


@in_world(areas=AREAS)
async def test_a_stop_takes_the_part_that_only_vpc_root_can_delete(w):
    b = await w.browser(unlocked=True)
    root_disk(w, 0, {"offset": 1000})
    for name, refusal in (("x", None), ("y", VpcError("locked", "No."))):
        w.root.answers["upload_drop"] = refusal or True
        answer = await as_root(w, b, name)
        assert (await put(w, answer["url"], DATA[:1000]))[1] == {"offset": 1000}
        assert (await b.req("transfers.cancel", id=answer["id"]))["ok"]  # also when vpc-root will not
        call = w.root.of("upload_drop")[-1]
        about = {"dir": "/etc", "name": name, "size": len(DATA), "mtime": 1}
        assert (call["sid"], call["about"]) == (b.ready["sid"], about)
    assert {row["state"] for row in w.app.transfers.book.shown([])} == {"cancelled"}
