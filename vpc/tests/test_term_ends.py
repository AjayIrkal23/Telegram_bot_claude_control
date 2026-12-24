"""How a terminal ends: by itself, closed elsewhere, or after a day in which nobody used it. And that nothing else ends it."""
import asyncio
import time

from test_agent_core_world import eventually
from test_term_view import scenario

from vpc.agent.term import idle
from vpc.tests.data.term_files.terms import do, new, own_shell, rows, shows, text, view  # noqa: F401


@scenario
async def test_what_ended_well_goes_and_what_ended_with_an_error_stays(w, tmp_path):
    well, badly = await new(w, tmp_path), await new(w, tmp_path)
    good, bad = await view(w, well), await view(w, badly)
    await good.key(b"exit\r")
    await bad.key(b"echo why; exit 3\r")
    await eventually(lambda: good.over, 5)
    assert good.last("exit") == {"t": "exit", "status": 0} and good.last("state")["dead"]
    await eventually(lambda: bad.last("exit"), 5)
    assert bad.last("exit") == {"t": "exit", "status": 3} and bad.last("state")["status"] == 3 and not bad.over
    row, = await rows(w)
    assert (row["id"], row["dead"], row["status"], row["folder"]) == (badly, True, 3, str(tmp_path))
    assert "why" in await text(w, badly)
    answer = await w.b.req("term.paste", id=badly, text="x")
    assert answer["code"] == "refused"
    await bad.close()
    await do(w, "term.close", id=badly, everything=False)
    assert await rows(w) == []


@scenario
async def test_closed_elsewhere(w, tmp_path):
    term = await new(w, tmp_path)
    seen = await view(w, term)
    await do(w, "term.close", id=term, everything=True)
    await eventually(lambda: seen.over, 5)
    assert seen.last("exit") == {"t": "exit", "status": None}


@scenario
async def test_only_what_is_idle_ends(w, tmp_path):
    shell, busy, seen_one = await new(w, tmp_path), await new(w, tmp_path), await new(w, tmp_path)
    await w.terms.tmux("send-keys", "-t", f"={busy}:", "sleep 300", "Enter")
    seen = await view(w, seen_one)
    for _ in range(50):
        if {row["id"]: row["command"] for row in await rows(w)}[busy] == "sleep":
            break
        await asyncio.sleep(0.05)
    now = time.time()
    await idle.sweep(w.terms, now + 23 * 3600)
    assert {row["id"] for row in await rows(w)} == {shell, busy, seen_one}
    await idle.sweep(w.terms, now + 25 * 3600)
    assert {row["id"] for row in await rows(w)} == {busy, seen_one}
    await seen.close()


@scenario
async def test_the_agent_sweeps_by_itself(w, tmp_path):
    await new(w, tmp_path)
    await shows(w, (await rows(w))[0]["id"], "$")
    for _ in range(3):
        w.later(9 * 3600)
        await asyncio.sleep(0.3)
    for _ in range(50):
        if not await rows(w):
            return
        await asyncio.sleep(0.1)
    raise AssertionError("the shell that nobody used for a day is still there")
