"""What cannot be sent, does not fit or does not come: it costs that one thing, and never the connection, the login or
the list in which it stands."""
import asyncio
import json

import pytest
from test_agent_core_world import World, eventually, in_world
from test_chatfiles_world import here  # noqa: F401  (a fixture)

from vpc.agent import areas as areas_package
from vpc.agent import dispatch, env
from vpc.agent.context import VpcError


@pytest.mark.parametrize("bad", [{"wifi": {1, 2}}, {"wifi": float("nan")}, ["wifi"], "wifi"])
def test_a_login_when_an_area_says_what_cannot_be_sent(bad):
    async def broken(ctx):
        return bad

    async def good(ctx):
        return {"bt": True}

    async def run():
        async with World(areas={"bad": {"caps": broken}, "good": {"caps": good}}) as w:
            caps = (await w.browser()).ready["caps"]
            assert caps["bt"] is True and "wifi" not in caps
    asyncio.run(run())


def test_a_pc_that_is_busy_has_not_lost_what_it_can_do(monkeypatch):
    monkeypatch.setattr(areas_package, "CAPS_WAIT", 0.2)
    state = {"desktop": True, "wifi": True}

    async def desktop():
        if state["desktop"] is None:
            raise VpcError("timeout", "loginctl did not answer in time.")
        return state["desktop"]
    monkeypatch.setattr(env, "desktop", desktop)

    async def caps(ctx):
        if state["wifi"] is None:
            await asyncio.sleep(3600)
        return {"wifi": state["wifi"]}

    async def run():
        async with World(areas={"net": {"caps": caps}}) as w:
            async def now():
                caps = (await w.browser()).ready["caps"]
                return caps["desktop"], caps["wifi"]
            assert await now() == (True, True)
            state.update(desktop=None, wifi=None)
            assert await now() == (True, True)
            state.update(desktop=False, wifi=False)                 # but what it says counts
            assert await now() == (False, False)
            state.update(desktop=None, wifi=None)
            assert await now() == (False, False)
    asyncio.run(run())


@in_world()
async def test_an_unlock_too_long_for_vpc_root_is_refused(w):
    b = await w.browser()
    many = ",".join(["1e9"] * 1_048_000)                            # 4 MiB here, and longer as Python writes it
    await b.ws.send_str(f'{{"t":"unlock","id":70,"seal":[{many}]}}')
    answer = await b.until(lambda m: m["t"] == "res" and m["id"] == 70)
    assert answer["code"] == "bad_args"
    assert (await b.ask("unlock", seal={}))["ok"]                   # the browser is still there


async def _refuses(ctx, args):
    raise VpcError("refused", "Not this one.", {"why": float("nan") if args["host"] == "nan" else {1}})


async def _gives_up(ctx, args):
    await asyncio.wait_for(asyncio.sleep(60), 0.05 if args["path"] == "/quick" else 60)


ACTIONS = {"net.ping": _refuses, "files.stat": _gives_up}


@in_world(areas={"x": {"HANDLERS": ACTIONS}})
async def test_a_refusal_that_carries_what_cannot_be_sent_still_comes(w):
    b = await w.browser()
    for host in ("nan", "set"):
        answer = await b.req("net.ping", host=host)
        assert (answer["code"], answer["msg"], answer["extra"]) == ("refused", "Not this one.", {})


def test_the_words_for_what_took_too_long(monkeypatch):
    monkeypatch.setattr(dispatch, "LIMIT", 1)

    @in_world(areas={"x": {"HANDLERS": ACTIONS}})
    async def test(w):
        b = await w.browser(unlocked=True)
        quick, slow = await b.req("files.stat", path="/quick"), await b.req("files.stat", path="/slow")
        assert (quick["code"], quick["msg"]) == ("timeout", "mercy did not answer in time.")
        assert (slow["code"], slow["msg"]) == ("timeout", "mercy took longer than 1 s for this.")
    test()


@in_world()
async def test_the_jobs_come_also_when_their_rows_do_not_fit(w):
    b = await w.browser(unlocked=True, max_msg_size=0)

    def found(letter):
        async def work(job):
            job.update(rows=[{"path": f"/{n}/" + letter * 3000} for n in range(1000)])
        return work
    for letter in "abc":                                            # 3 MB each, and 8 MiB is the longest message
        w.app.ctx.jobs.start(letter, found(letter))
        await eventually(lambda: all(job["state"] == "done" for job in w.app.jobs.all.values()))
        w.later(2)
    await b.ask("sub", topic="jobs")
    rows = (await b.until(lambda m: m["t"] == "ev"))["data"]["rows"]
    assert [job["title"] for job in rows] == ["c", "b", "a"]        # the newest one whole
    assert [len(job["rows"]) for job in rows[:2]] == [1000, 1000] and 500 < len(rows[2]["rows"]) < 1000
    assert [len(job["rows"]) for job in w.app.jobs.rows()] == [1000] * 3

    async def odd(job):
        job.update(rows=[{"bytes": 1}, {"bytes": float("nan")}, {"bytes": 2}])
    w.app.ctx.jobs.start("d", odd)                                  # and the topic goes on
    event = await b.until(lambda m: m["t"] == "ev" and m["data"]["rows"][0]["state"] == "done"
                          and m["data"]["rows"][0]["title"] == "d")
    assert event["data"]["rows"][0]["rows"] == [{"bytes": 1}, {"bytes": 2}]


@pytest.mark.parametrize("damaged", ["[1]", '"text"', "5", "null", '{"c1": 5, "c2": null}'])
def test_the_agent_starts_with_a_damaged_note(damaged):
    @in_world()
    async def test(w):
        for key in ("changes", "open"):
            w.app.state[key] = json.loads(damaged)
        await w.restart()
        assert w.app.server._runner and w.app.relock._noted() == set()
        await eventually(lambda: not w.app.changes.busy())
    test()


def test_every_folder_of_projects_is_a_place(here, tmp_path):  # noqa: F811
    for name in ("work/CODE", "old/Downloads"):
        (tmp_path / name).mkdir(parents=True)

    async def work(w):
        w.yes()
        page = await w.ask("open")
        assert [row["name"] for row in page["rows"]] == ["Home", "Downloads", "CODE", "CODE (work)", "Downloads (old)"]
        assert "report.pdf" in [row["name"] for row in (await w.find("Downloads"))["rows"]]
        assert (await w.find("CODE (work)"))["label"] == "CODE (work)"
    here(work, projects_roots=[f"{tmp_path}/CODE/", f"{tmp_path}/work/CODE", f"{tmp_path}/old/Downloads",
                               f"{tmp_path}/gone", str(tmp_path)])
