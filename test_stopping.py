"""Stopping a session from two sides at once, and what a look at all sessions says meanwhile. The two sides are programs of their
own, as the chat and the app are."""
import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

import agent
import sessions

# notes every Ctrl-C, and needs two seconds after the first
CLAUDE = """trap 'echo x >> "$1/keys"' INT
echo "Continue at https://claude.ai/code/session_$2."
until [ -s "$1/keys" ]; do sleep 0.05; done
for n in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do sleep 0.1; done
"""


def begin(folder: Path, name: str, interactive: bool = False):
    where = folder / name
    where.mkdir()
    return sessions.start(where, ["sh", "-c", CLAUDE, "claude", str(where), name], interactive)


def keys(folder: Path) -> int:
    file = folder / "keys"
    return len(file.read_text().split()) if file.exists() else 0


def stops(name: str) -> subprocess.Popen:
    side = subprocess.Popen([sys.executable, str(Path(agent.__file__))], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    side.stdin.write(json.dumps({"op": "stop", "args": {"names": [name]}}))
    side.stdin.close()
    return side


def until(true, seconds: float = 20) -> None:
    end = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < end
        time.sleep(0.02)


@pytest.mark.parametrize("interactive, presses", [(False, 1), (True, 2)])
@pytest.mark.parametrize("how", ["at once", "the first dies while the second waits", "the first dies before the second comes"])
def test_claude_gets_its_ctrl_c_once_whoever_stops_it(how, interactive, presses, tmp_path: Path):
    s = asyncio.run(begin(tmp_path, "api", interactive))
    first = stops(s.name)
    if how == "at once":
        sides = [first, stops(s.name)]
    else:
        until(lambda: keys(tmp_path / "api") == presses)
        waits = [stops(s.name)] if "waits" in how else []
        time.sleep(0.6 if waits else 0)
        first.kill()
        assert first.wait() != 0
        sides = waits or [stops(s.name)]
    assert [json.loads(side.stdout.read()) for side in sides] == [{"ok": None}] * len(sides)
    for side in (first, *sides):
        side.wait()
        side.stdout.close()
    assert keys(tmp_path / "api") == presses                                # and it had the time to end by itself
    assert asyncio.run(sessions.list_sessions()) == []


def test_a_look_at_all_sessions_says_which_one_is_being_stopped(tmp_path: Path, monkeypatch):
    async def run():
        for name in ("api", "shop", "web"):
            await begin(tmp_path, name)
        dead = await sessions.start(tmp_path, ["sh", "-c", "echo https://claude.ai/code/session_dead; exit 1"])
        await asyncio.sleep(0.5)
        side = stops("rc-shop")
        await asyncio.to_thread(until, lambda: keys(tmp_path / "shop") == 1)

        looks, real = [], sessions._tmux

        async def counted(*args):
            looks.append(args[0])
            return await real(*args)

        with monkeypatch.context() as patched:
            patched.setattr(sessions, "_tmux", counted)
            rows = {row["name"]: row for row in await agent.OPS["running"]()}
        assert looks == ["list-panes", "capture-pane"]                      # however many there are
        assert {name: row["stopping"] for name, row in rows.items()} == {"rc-api": False, "rc-shop": True, "rc-web": False, dead.name: False}
        assert {name: row["url"] for name, row in rows.items()} == {
            dead.name: None, **{f"rc-{name}": f"https://claude.ai/code/session_{name}" for name in ("api", "shop", "web")}}
        assert all(abs(time.time() - row["since"]) < 30 for row in rows.values())
        page = await agent.OPS["session"](agent.mark("rc-shop"))
        assert page["stopping"] and {key: page[key] for key in rows["rc-shop"]} == rows["rc-shop"] and "Continue at" in page["tail"]

        # who stopped it is gone, and it runs on: after the longest time that a stop can take it is a running session again
        await sessions._tmux("set-option", "-t", "=rc-web:", "@stopping", str(int(time.time() - sessions.GRACE - sessions.TERM_GRACE) - 1))
        assert not next(s for s in await sessions.list_sessions() if s.name == "rc-web").stopping
        await asyncio.to_thread(side.wait)
        side.stdout.close()

    asyncio.run(run())


def ended(folder: Path):
    return sessions.start(folder, ["sh", "-c", "exit 1"])


def test_the_number_of_an_ended_claude_may_belong_to_another_program_now(tmp_path: Path, monkeypatch):
    other, real = subprocess.Popen(["sleep", "60"]), sessions._tmux

    async def reused(*args):
        code, out = await real(*args)
        return code, out.replace(out.split(",")[1], str(other.pid), 1) if args[:2] == ("list-panes", "-s") else out

    async def run():
        s = await ended(tmp_path)
        while not (await sessions.find(tmp_path)).dead:
            await asyncio.sleep(0.05)
        monkeypatch.setattr(sessions, "GRACE", 1.0)
        monkeypatch.setattr(sessions, "_tmux", reused)
        await sessions.stop(s.name)
        assert await sessions.list_sessions() == []

    try:
        asyncio.run(run())
        assert other.poll() is None
    finally:
        other.kill()
        other.wait()


def test_clear_takes_what_has_ended_and_keeps_what_was_started_anew_a_moment_ago(tmp_path: Path, monkeypatch):
    real = sessions.list_sessions

    async def a_moment_old():
        return [sessions.Session(s.name, s.folder, True) for s in await real()]

    async def run():
        runs = await begin(tmp_path, "api")
        (tmp_path / "shop").mkdir()
        over = await ended(tmp_path / "shop")
        while not (await sessions.find(tmp_path / "shop")).dead:
            await asyncio.sleep(0.05)
        await sessions.clear([runs.name])
        assert {s.name for s in await real()} == {runs.name, over.name}      # not what he did not name either
        monkeypatch.setattr(sessions, "list_sessions", a_moment_old)
        await sessions.clear([runs.name, over.name])
        assert [(s.name, s.dead) for s in await real()] == [(runs.name, False)]

    asyncio.run(run())


@pytest.mark.parametrize("interactive", [False, True])
def test_a_started_session_says_itself_which_kind_it_is(interactive, tmp_path: Path):
    """Where its link stands depends on that: in a resumed chat, any other link is only a quoted one."""
    async def run():
        assert (await begin(tmp_path, "api", interactive)).interactive == interactive
        again = await sessions.start(tmp_path / "api", ["true"], not interactive)      # it runs already and is handed out
        assert again.interactive == interactive

    asyncio.run(run())


def test_a_session_that_goes_during_the_look_does_not_hide_the_others(tmp_path: Path):
    async def run():
        found = [await begin(tmp_path, name) for name in ("api", "shop", "web")]
        await asyncio.sleep(0.5)
        gone = [sessions.Session(f"rc-gone{n}", "/r/gone", False) for n in range(3)]
        links = await sessions.links([gone[0], found[0], gone[1], gone[2], found[1], found[2]])
        assert {name: url for name, url in links.items() if url} == {
            f"rc-{name}": f"https://claude.ai/code/session_{name}" for name in ("api", "shop", "web")}
        assert await sessions.links([]) == {} and await sessions.links(gone) == {}

    asyncio.run(run())
