"""The idle lock (15 minutes) and a page that asks by itself: the tree of the editor lists its folders every 20 s."""
import asyncio

from test_agent_core_world import World, eventually

from vpc.agent.areas import files as files_area
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401


def test_a_look_at_a_folder_counts_as_use():
    async def run():
        async with World(areas={"files": files_area}) as w:
            b = await w.browser(unlocked=True)
            for _ in range(3):
                await b.req("files.list", path=w.dir, hidden=True, sort="name", desc=False, page=0)
                w.later(20)
            await eventually(lambda: len(w.root.of("active")) >= 2)
            print("files.list alone told vpc-root that he is there,", len(w.root.of("active")), "times")
    asyncio.run(run())


@scenario
async def test_nobody_there_and_unlocked_for_hours(lab):
    async with lab() as it:
        desk = await it.ready("desk", tg=False, platform="browser")
        await it.op("check", sid=desk.sid)
        minutes = 0
        while (await it.op("check", sid=desk.sid))["unlocked"]:
            it.pass_time(60)
            minutes += 1
            if (await it.op("check", sid=desk.sid))["unlocked"]:
                await it.op("active", sid=desk.sid)         # what the agent sends for each files.list
        print("with the page asking by itself: locked after", minutes, "minutes")
        await desk.unlock()
        minutes = 0
        while (await it.op("check", sid=desk.sid))["unlocked"]:
            it.pass_time(60)
            minutes += 1
        print("without: locked after", minutes, "minutes")
