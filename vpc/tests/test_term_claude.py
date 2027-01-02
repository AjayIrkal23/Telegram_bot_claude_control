"""A session of Claude as a terminal (contracts 21): `c<key>` on the bot's tmux server, here one of the test's own."""
import asyncio
import subprocess
from pathlib import Path
from unittest.mock import patch

from test_agent_core_world import eventually

import agent as bot  # the bot's own program: its marks and ours have to be the same
import sessions
from vpc.agent.term import claude
from vpc.agent.term import view as view_module
from vpc.agent.term.tmux import Tmux, surroundings
from vpc.common.ptybridge import Viewer
from vpc.tests.data.term_files.terms import SIZE, desk, do, own_shell, refused, shows, text, view  # noqa: F401

FAKE = Path(__file__).parent / "data/term_files/fake_claude.py"


def scenario(work):
    def test(tmp_path):
        async def run():
            async with desk() as w:
                assert sessions.SOCKET.startswith("vpct-")
                folder = tmp_path / "face_detect"
                folder.mkdir()
                session = await sessions.start(folder, ["/usr/bin/python3", str(FAKE)])
                await work(w, session.name, f"c{bot.mark(session.name)}")
        asyncio.run(run())
    test.__name__, test.__doc__ = work.__name__, work.__doc__
    return test


def size(name: str) -> str:
    return subprocess.run(["tmux", "-L", sessions.SOCKET, "display-message", "-p", "-t", f"={name}:",
                           "#{window_width}x#{window_height} #{session_attached}"], capture_output=True, text=True).stdout.strip()


async def becomes(name: str, wanted: str) -> None:
    await eventually(lambda: size(name) == wanted, 20)


@scenario
async def test_it_is_seen_and_typed_into_and_gets_its_width_back(w, name, term):
    assert size(name) == "220x50 0"
    seen = await view(w, term, cols=60, rows=30)
    assert seen.said[0] == {"t": "ok", "id": term, "title": "face_detect", "root": False}
    await becomes(name, "60x30 1")
    await seen.sees("❯".encode())
    await seen.key(b"hello\r")
    await seen.sees(b"you said: hello")
    await seen.sees(b"\x1b[38;2;215;119;87m")                       # its true colour, not the nearest of 256
    assert "you said: hello" in await text(w, term)
    # A box in his width. The one of the welcome may be from before he came: then its top has scrolled away by now.
    await seen.key(b"ask\r")
    await seen.sees("❯ 1. Yes".encode())
    assert "╭" + "─" * 58 + "╮" in await text(w, term)
    # the bot reads the link of a session from its screen: it has to be wide again as soon as he has gone
    await seen.close()
    await becomes(name, "220x50 0")


@scenario
async def test_keys_and_pastes_of_claude_code(w, name, term):
    """Shift+Tab, Esc, a new line in the input, and a paste of three lines, which sends nothing by itself."""
    seen = await view(w, term)
    await seen.sees("❯".encode())
    await seen.key(b"\x1b[Z")
    await seen.sees(b"mode: accept edits")
    await seen.key(b"one\x1b\rtwo\r")
    await seen.sees(b"you said: one|two")
    await do(w, "term.paste", id=term, text="eins\nzwei\ndrei")
    await seen.sees(b"pasted 3 lines")
    await seen.key(b"\r")
    await seen.sees(b"you said: eins|zwei|drei")                    # all of it with this Enter, so none before
    assert (await text(w, term)).count("you said: ") == 2
    await seen.key(b"ask\r")                                        # a question that is answered with the arrows
    await seen.sees("❯ 1. Yes".encode())
    await seen.key(b"\x1b[B\x1b[B\r")
    await seen.sees(b"chosen: 3. No")
    await seen.key(b"\x1b")
    await seen.sees(b"interrupted")
    await seen.close()


@scenario
async def test_it_is_not_ours_to_close_or_rename(w, name, term):
    for act, more in (("close", {"everything": True}), ("rename", {"title": "x"})):
        answer = await refused(w, f"term.{act}", id=term, **more)
        assert answer["code"] == "refused" and answer["msg"] == "Stop it on the page Claude."
    assert not (await sessions.list_sessions())[0].dead


@scenario
async def test_two_viewers_and_a_width_that_an_ended_agent_left(w, name, term):
    one, two = await view(w, term, cols=60, rows=30), await view(w, term, cols=60, rows=30)
    await becomes(name, "60x30 2")
    await one.close()
    await becomes(name, "60x30 1")
    await claude.widen_again()
    assert size(name) == "60x30 1"                                  # somebody still looks
    await w.restart()                                               # the agent ends without a chance to clean up
    await becomes(name, "220x50 0")
    await two.close()


def chosen(name: str) -> list[str]:
    """What is set for this session alone, of what a viewer of the app changes."""
    return [subprocess.run(["tmux", "-L", sessions.SOCKET, "show-options", "-v", "-t", f"={name}:", option],
                           capture_output=True, text=True).stdout.strip() for option in ("status", "prefix", "prefix2", "mouse")]


@scenario
async def test_afterwards_he_has_his_keys_back_at_the_pc(w, name, term):
    """With no prefix key left he could not leave the session with the keyboard there."""
    seen = await view(w, term, cols=60, rows=30)
    await becomes(name, "60x30 1")
    await eventually(lambda: chosen(name) == ["off", "None", "None", "off"], 5)
    at_the_pc = Viewer([*claude.server().argv, "attach", "-t", f"={name}"], surroundings(), 80, 24, lambda _: None)
    try:
        await eventually(lambda: size(name).endswith(" 2"), 20)
        looks, real = [], view_module.Claude.row

        async def row(self, exactly=False):
            looks.append(1)
            return await real(self, exactly)
        with patch.object(view_module.Claude, "row", row):
            await seen.close()
            await eventually(lambda: chosen(name) == ["", "", "", ""], 20)  # while he still sits at it
        assert len(looks) < 20                                              # at once, not after the last of 100 looks
        assert size(name).endswith(" 1") and not size(name).startswith("220x50")     # and keeps his size
    finally:
        at_the_pc.close()
    await eventually(lambda: size(name).endswith(" 0"), 20)
    await claude.widen_again()
    assert size(name) == "220x50 0" and chosen(name) == ["", "", "", ""]


@scenario
async def test_who_comes_while_the_last_one_goes_keeps_his_size(w, name, term):
    """As after a broken line. For a moment tmux knows of nobody, and the window may not be widened under him for good."""
    one = await view(w, term, cols=100, rows=40)
    await becomes(name, "100x40 1")
    real, reached, on = claude.make_ready, asyncio.Event(), asyncio.Event()

    async def held(name):
        await real(name)
        reached.set()
        await on.wait()
    with patch.object(claude, "make_ready", held):
        two = await view(w, term, cols=60, rows=30)
        await reached.wait()
        await one.close()
        await eventually(lambda: size(name).endswith(" 0"), 20)
        await claude.widen_again()                                  # what the one who goes does, and the sweep
        on.set()
        await becomes(name, "60x30 1")
    await two.close()
    await becomes(name, "220x50 0")
    assert not +claude.looking                                      # else it would never be widened again


@scenario
async def test_a_window_is_not_widened_when_somebody_came_in_between(w, name, term):
    """The widening is asked of tmux a moment after the look whether anybody is there."""
    await claude.make_ready(name)
    real = Tmux.run

    async def run(self, *args, **more):
        if args[0] != "list-sessions":
            with patch.object(Tmux, "run", real):
                await claude.make_ready(name)
        return await real(self, *args, **more)
    follows = ("show-options", "-w", "-v", "-t", f"={name}:", "window-size")
    with patch.object(Tmux, "run", run):
        await claude.widen_again()
    assert await claude.server()(*follows) == "latest\n"            # else the window keeps its width when he is there
    await claude.widen_again()
    assert await claude.server()(*follows) == "manual\n"


@scenario
async def test_who_goes_before_tmux_has_him_is_not_counted_for_ever(w, name, term):
    async def broken(name):
        raise OSError("no more processes")
    with patch.object(claude, "make_ready", broken):
        seen = await view(w, term)
        await eventually(lambda: seen.over, 20)
    assert not +claude.looking


@scenario
async def test_the_logins_of_the_bot_are_nobodys_to_see(w, name, term):
    subprocess.run(["tmux", "-L", sessions.SOCKET, "new-session", "-d", "-s", "auth-login", "sleep", "60"], check=True)
    for hidden in (f"c{claude.key('auth-login')}", "cauth-login", f"c{claude.key('nothing')}"):
        assert (await w.b.req("term.attach", id=hidden, **SIZE))["code"] in ("not_found", "bad_args")
    assert [row["id"] for row in await claude.rows()] == [term]


@scenario
async def test_ended_it_stays_readable(w, name, term):
    seen = await view(w, term)
    await seen.sees("❯".encode())
    await seen.key(b"quit\r")
    await eventually(lambda: seen.last("exit"), 20)
    assert seen.last("exit") == {"t": "exit", "status": 0} and not seen.over
    assert (await sessions.list_sessions())[0].dead                 # the bot's: it is taken away on the page Claude
    await seen.close()
