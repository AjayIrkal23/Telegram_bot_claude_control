"""An upload that is asked for again after it is over: its answer got lost, another device has stopped it, or it took longer
than its address was meant to live."""

import time

from test_agent_core_transfer import DATA, cut_after, file_args, put
from test_agent_core_world import eventually, in_world
from test_transfer_breaks import between, parts, raw
from test_transfer_sum import total

from vpc.agent.areas import files, transfers
from vpc.common.files import Upload

AREAS = {"files": files, "transfers": transfers}


async def is_over(w, url, offset=0):
    async with w.http.put(f"http://agent{url}", data=b"", headers={"X-Offset": str(offset)}) as answer:
        return answer.status == 404


@between
async def test_a_copy_whose_answers_get_lost_is_done(p):
    """Else the next question finds no address, and the copy ends as stopped with all the files behind this one."""
    made = p.make(a=100, b=200, c=300, d=400)
    p.line.lost = 2
    await p.hand_over(list(made))
    row = await p.over("done")
    assert p.arrived() == made and row["files_done"] == 4 and not p.line.lost


async def saved_unheard(w, b, name="a b.bin"):
    """The browser loses its line while the file gets its name -> the address."""
    url = (await b.req("files.upload", **file_args(w, name, size=3)))["data"]["url"]
    real, saving = Upload.finish, []

    def slow(part):
        saving.append(True)
        time.sleep(0.3)
        return real(part)

    Upload.finish = slow
    try:
        head = "X-Offset: 0\r\nContent-Length: 3\r\n"
        _, writer = await raw(w, f"{url}?sum={total(b'abc')}", head, b"abc")
        await eventually(lambda: saving)
        writer.close()
        await eventually(lambda: not w.app.transfers._running)
    finally:
        Upload.finish = real
    return url


@in_world(areas=AREAS)
async def test_the_page_hears_afterwards_that_its_file_was_saved(w):
    """Else it is told that the name is taken, by its own file, and asks him whether it should be replaced."""
    b = await w.browser(unlocked=True)
    url = await saved_unheard(w, b)
    for _ in range(2):
        assert await put(w, f"{url}?sum=later", b"") == (200, {"offset": 3})  # the page asks how much came
        said = await put(w, f"{url}?sum={total(b'abc')}", b"", 3)
        assert said == (200, {"saved": f"{w.dir}/a b.bin"})
    assert not parts(w.dir) and len(w.root.lines()) == 1


@in_world(areas=AREAS)
async def test_nobody_else_hears_it(w):
    """Not who has another sum or none, not after a lock of everything, and not for ever."""
    url = await saved_unheard(w, await w.browser(unlocked=True))
    for query in ("", f"?sum={total(b'abd')}", "?sum=x"):
        assert await is_over(w, url + query, 3), query
    w.later(12 * 3600 + 1)
    assert await is_over(w, f"{url}?sum=later")
    url = await saved_unheard(w, await w.browser(unlocked=True), "second")
    w.root.event("lock_all")
    await eventually(lambda: not w.app.transfers.again._saved)
    assert await is_over(w, f"{url}?sum=later")


@in_world(areas=AREAS)
async def test_stop_on_another_device_stops_an_upload(w):
    """The page sees only a line that breaks, and asks for a new address by itself: that is refused once, with the reason."""
    b, other = await w.browser(unlocked=True), await w.browser("laptop", unlocked=True)
    answer = (await b.req("files.upload", **file_args(w)))["data"]
    head = f"X-Offset: 0\r\nContent-Length: {len(DATA)}\r\n"
    _, writer = await raw(w, answer["url"], head, DATA[:1000])
    await eventually(lambda: parts(w.dir))
    assert (await other.req("transfers.cancel", id=answer["id"]))["ok"]
    writer.close()
    assert await is_over(w, answer["url"])
    again = await b.req("files.upload", **file_args(w))
    assert (again["code"], again["extra"]) == ("refused", {"reason": "stopped"})
    assert (await b.req("files.upload", **file_args(w)))["ok"]  # he has seen it, and tapped "Try again"


@in_world(areas=AREAS)
async def test_an_upload_that_takes_longer_than_a_night(w):
    b = await w.browser(unlocked=True)
    url = (await b.req("files.upload", **file_args(w)))["data"]["url"]
    for at in range(4):
        await cut_after(w, url, at * 1000, DATA[at * 1000 : (at + 1) * 1000])
        await eventually(lambda: not w.app.transfers._running)
        w.later(11 * 3600)
    assert (await put(w, url, DATA[4000:], 4000))[0] == 200


@in_world(areas=AREAS)
async def test_an_address_that_nobody_uses_ends(w):
    b = await w.browser(unlocked=True)
    url = (await b.req("files.upload", **file_args(w)))["data"]["url"]
    w.later(12 * 3600 + 1)
    assert await is_over(w, url)
