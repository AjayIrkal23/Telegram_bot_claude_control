"""A long job or command has ended: what the agent hands to vpc-root for his phones (contracts 19.6)."""

import asyncio

import pytest

from vpc.agent.context import VpcError
from vpc.agent.sockets import Open
from vpc.tests.data.push.watched import WANTED, watched

# jobs


@pytest.mark.parametrize(
    ("seconds", "state", "words"),
    [
        (59, "done", None),
        (60, "done", "has ended"),
        (61, "failed", "has failed"),
        (3600, "cancelled", None),
    ],
)
def test_a_job_of_a_minute_is_told_once(seconds, state, words):
    @watched
    async def scenario(w):
        job = w.job()
        await asyncio.sleep(0.4)
        await w.step(seconds)
        w.root.event("job", **{**job, "state": state})
        await asyncio.sleep(0.5)
        await w.step(10, 3)
        assert w.told() == ([("job", f"Upgrade 12 packages {words}.", "activity", "job:j1", False)] if words else [])

    scenario()


@watched
async def test_a_job_that_was_over_before_anybody_looked_is_no_news(w):
    w.job(state="done", started=int(w.app.clock.now()) - 500)
    await asyncio.sleep(0.4)
    await w.step(10, 2)
    assert w.told() == []


@watched
async def test_a_title_that_holds_a_secret_is_masked(w):
    job = w.job("curl -u ajay:hunter2 --password geheim https://x")
    await asyncio.sleep(0.4)
    await w.step(61)
    w.root.event("job", **{**job, "state": "done"})
    await asyncio.sleep(0.5)
    ((_, text, *_),) = w.told()
    assert "hunter2" not in text and "geheim" not in text and "secret line" not in text


@watched
async def test_a_restart_of_the_agent_neither_loses_nor_repeats_it(w):
    job = w.job()
    await asyncio.sleep(0.4)
    await w.step(61)
    w.root.replay = [("job", {**job, "state": "done"})]  # it ended while the agent was away
    await w.restart()
    await asyncio.sleep(0.4)
    await w.step(10, 2)
    assert len(w.told()) == 1
    await w.restart()
    await asyncio.sleep(0.4)
    await w.step(10, 2)
    assert len(w.told()) == 1


@watched
async def test_when_vpc_root_is_away_for_a_moment_it_is_told_afterwards_and_a_refusal_is_the_end(w):
    first, second = w.job(), w.job(id="j2")
    await asyncio.sleep(0.4)
    await w.step(61)
    w.root.answers["notice"] = VpcError("failed", "away")
    w.root.event("job", **{**first, "state": "done"})
    await asyncio.sleep(0.5)
    w.root.answers["notice"] = True
    before = len(w.told())
    await w.step(10)
    assert before == 1 and len(w.told()) == 2 and w.told()[0] == w.told()[1]
    w.root.answers["notice"] = VpcError("busy", "enough")
    w.root.event("job", **{**second, "state": "done"})
    await asyncio.sleep(0.5)
    await w.step(10, 3)
    assert len(w.told()) == 3


@watched
async def test_a_full_disk_that_no_phone_took_is_said_again_after_a_day_or_when_it_fills_anew(w):
    async def look(free: int, seconds: int = 300) -> int:
        w.disks = [{"mount": "/", "total": 466 << 30, "used": (466 - free) << 30}]
        await w.step(seconds)
        return len(w.told())

    w.root.answers["notice"] = False  # vpc-root: no phone took it
    assert await look(9) == 1
    assert await look(9) == 1 and await look(9) == 1  # not every five minutes: that eats the 20 an hour
    assert await look(9, 86400) == 2
    assert await look(90) == 2 and await look(9) == 3  # free in between: no waiting
    w.root.answers["notice"] = True
    assert await look(9, 86400) == 4
    assert await look(9, 86400) == 4  # a phone has it: told


@watched
async def test_a_full_disk_without_an_answer_in_time_is_said_again_the_next_day(w):
    w.root.answers["notice"] = VpcError("timeout", "no answer")  # vpc-root's queue to the phones was long
    w.disks = [{"mount": "/", "total": 466 << 30, "used": 457 << 30}]
    await w.step(300)
    await w.step(300)
    assert len(w.told()) == 1  # it may be on a phone: not every five minutes
    await w.step(86400)
    assert len(w.told()) == 2


# terminals


def term(command: str, viewers: int = 0, **over) -> dict:
    return {
        "id": "t1",
        "title": "web",
        "root": False,
        "folder": "/",
        "command": command,
        "created": 1,
        "dead": False,
        "status": None,
        "viewers": viewers,
        **over,
    }


async def runs(w, command: str, seconds: int, end: dict | None = None) -> list[tuple]:
    w.terms = [term("zsh")]
    await w.step(10)
    w.terms = [term(command)]
    await w.step(10)
    await w.step(seconds)
    w.terms = [term(**{"command": "zsh", **(end or {})})]
    await w.step(10, 3)
    return w.told()


@pytest.mark.parametrize(
    ("command", "seconds", "end", "told"),
    [
        ("npm", 60, {}, True),
        ("npm", 60, {"command": "-bash"}, True),
        ("npm", 60, {"command": "npm", "dead": True}, True),
        ("npm", 20, {}, False),
        ("bash", 600, {}, False),
    ],
)
def test_a_long_command_is_told_when_nobody_was_looking(command, seconds, end, told):
    @watched
    async def scenario(w):
        found = await runs(w, command, seconds, end)
        assert found == ([("job", f"{command} in web has ended.", "terminal", "term:t1", False)] if told else [])

    scenario()


@pytest.mark.parametrize(("sees", "told"), [("t1", False), ("t2", True), ("", True)])
def test_only_a_page_that_he_can_see_holds_it_back(sees, told):
    """tmux counts everybody who is connected (`viewers`): also a tab behind another one and a phone in his pocket."""

    @watched
    async def scenario(w):
        page = Open("term", w.app, None)
        page.sees = sees
        w.app.sockets.open.add(page)
        found = await runs(w, "npm", 60, {"viewers": 1})
        w.app.sockets.open.discard(page)
        assert bool(found) == told

    scenario()


@watched
async def test_only_the_name_of_the_program_is_told_and_a_terminal_that_was_closed_says_nothing(w):
    assert (await runs(w, "/usr/bin/psql", 60, {"title": "--password geheim"}))[0][1] == "psql in --password *** has ended."
    w.terms = [term("npm")]
    await w.step(10)
    await w.step(70)
    w.terms = []
    await w.step(10, 2)
    assert len(w.told()) == 1


@watched
async def test_what_ended_while_nobody_wanted_it_is_not_told_later(w):
    job = w.job()
    await asyncio.sleep(0.4)
    w.root.answers["read"] = {"wanted": []}
    await w.step(31, 2)
    w.root.event("job", **{**job, "state": "done"})
    await asyncio.sleep(0.4)
    w.root.answers["read"] = {"wanted": WANTED}
    await w.step(31, 3)
    assert w.told() == []
