"""How a terminal ends: by itself, closed elsewhere, or after a day in which nobody used it. And that nothing else ends it."""
import asyncio
import time

from test_agent_core_world import eventually
from test_term_view import scenario

from vpc.agent.areas import terminal
from vpc.agent.term import idle
from vpc.tests.data.term_files.terms import clients, do, in_front, new, own_shell, rows, shows, text, view  # noqa: F401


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
    await eventually(lambda: clients(w) == 0)
    await idle.sweep(w.terms, time.time() + 25 * 3600)          # he may not have read yet why it ended
    assert [row["id"] for row in await rows(w)] == [badly]
    await do(w, "term.close", id=badly, everything=False)
    assert await rows(w) == []


@scenario
async def test_a_server_that_is_just_going_is_asked_again(w, tmp_path):
    """Its last session ends as a new one is asked for. tmux then answers that the server exited, and nothing was made."""
    real, said = w.terms.tmux.run, ["server exited unexpectedly"]

    async def run(*args, stdin=None):
        if args[0] == "new-session" and said:
            return 1, "", said.pop()
        return await real(*args, stdin=stdin)
    w.terms.tmux.run = run
    term = await new(w, tmp_path)
    assert not said and [row["id"] for row in await rows(w)] == [term]
    said.append("create window failed: no space left")           # any other trouble is said at once
    answer = await w.b.req("term.new", folder=str(tmp_path), cols=80, rows=24)
    assert answer["msg"] == "create window failed: no space left" and len(await rows(w)) == 1


@scenario
async def test_closed_elsewhere(w, tmp_path):
    term = await new(w, tmp_path)
    seen = await view(w, term)
    await do(w, "term.close", id=term, everything=True)
    await eventually(lambda: seen.over, 5)
    assert seen.last("exit") == {"t": "exit", "status": None}


@scenario
async def test_only_what_is_idle_ends(w, tmp_path):
    shell, busy, behind, seen_one = [await new(w, tmp_path) for _ in range(4)]
    await w.terms.tmux("send-keys", "-t", f"={busy}:", "sleep 300", "Enter")
    await shows(w, behind, "$")
    await w.terms.tmux("send-keys", "-t", f"={behind}:", "sleep 300 &", "Enter")
    seen = await view(w, seen_one)
    await shows(w, shell, "$")                                  # one that still starts is not alone yet
    await in_front(w, busy, "sleep")
    await shows(w, behind, "[1]")                               # bash is in front, and its job runs on
    now = time.time()
    await idle.sweep(w.terms, now + 23 * 3600)
    assert {row["id"] for row in await rows(w)} == {shell, busy, behind, seen_one}
    await idle.sweep(w.terms, now + 25 * 3600)
    assert {row["id"] for row in await rows(w)} == {busy, behind, seen_one}
    await seen.close()


@scenario
async def test_a_program_in_the_place_of_the_shell_is_no_idle_shell(w, tmp_path):
    """`exec ssh box`: one single program is left, as in a shell that waits. It prints nothing for a day and runs on."""
    term = await new(w, tmp_path)
    await shows(w, term, "$")
    await w.terms.tmux("send-keys", "-t", f"={term}:", "exec sleep 300", "Enter")
    await in_front(w, term, "sleep")
    await idle.sweep(w.terms, time.time() + 25 * 3600)
    assert [(row["id"], row["command"]) for row in await rows(w)] == [(term, "sleep")]


@scenario
async def test_the_day_begins_when_he_stops_looking(w, tmp_path):
    """A page that stood open for days: its line breaks for a minute, and the terminal has to be there still."""
    term = await new(w, tmp_path)
    seen = await view(w, term)
    await seen.sees(b"$")
    w.root.unlocked["phone"] = w.app.clock.now() + 30 * 86400
    for _ in range(3):
        w.later(9 * 3600)
        await asyncio.sleep(0.3)
    assert not seen.over
    await seen.close()
    await eventually(lambda: clients(w) == 0)
    for _ in range(3):
        w.later(idle.EVERY + 1)
        await asyncio.sleep(0.3)
    assert [row["id"] for row in await rows(w)] == [term]
    w.later(25 * 3600)
    await gone(w)


@scenario
async def test_a_new_start_of_the_agent_leaves_him_time_to_come_back(w, tmp_path):
    """It cannot know who has looked before: a new version of the app would else close what he has open."""
    term = await new(w, tmp_path)
    await shows(w, term, "$")
    w.clock_file.write_text(str(25 * 3600))
    await w.restart()
    w.terms = terminal.of(w.app)
    await asyncio.sleep(0.5)
    assert [row["id"] for row in await rows(w)] == [term]


@scenario
async def test_one_that_he_opens_in_the_moment_of_the_sweep_stays(w, tmp_path):
    term = await new(w, tmp_path)
    await shows(w, term, "$")
    real, seen = w.terms.alone, []

    async def alone(row):
        found = await real(row)
        seen.append(await view(w, term))
        await eventually(lambda: clients(w) == 1)
        return found
    w.terms.alone = alone
    await idle.sweep(w.terms, time.time() + 25 * 3600)
    assert seen and [row["id"] for row in await rows(w)] == [term]
    await seen[0].close()


async def gone(w) -> None:
    for _ in range(100):
        if not await rows(w):
            return
        await asyncio.sleep(0.05)
    raise AssertionError("the shell that nobody used for a day is still there")


@scenario
async def test_the_agent_sweeps_by_itself(w, tmp_path):
    await new(w, tmp_path)
    await shows(w, (await rows(w))[0]["id"], "$")
    for _ in range(3):
        w.later(9 * 3600)
        await asyncio.sleep(0.3)
    await gone(w)
