"""A download of a file of /proc or /sys: it says size 0 or 4096 whatever it holds, so only reading it tells."""

from pathlib import Path

from test_agent_core_world import eventually, in_world
from test_transfer_sum import total

from vpc.agent.areas import files, transfers

AREAS = {"files": files, "transfers": transfers}


@in_world(areas=AREAS)
async def test_it_comes_whole_with_its_sum_and_the_list_says_how_much(w):
    b = await w.browser(unlocked=True)
    for path in ("/proc/version", "/sys/class/net/lo/mtu"):
        holds = Path(path).read_bytes()
        url = (await b.req("files.download", items=[path]))["data"]["url"]
        async with w.http.get(f"http://agent{url}?sum=1") as answer:
            assert (answer.status, await answer.read(), answer.headers["X-Sum"]) == (200, holds, total(holds))
        row = w.app.transfers.book.shown([])[0]
        await eventually(lambda row=row: w.app.transfers.book.rows[row["id"]]["state"] == "done")
        assert (row["name"], row["size"]) == (Path(path).name, len(holds))
