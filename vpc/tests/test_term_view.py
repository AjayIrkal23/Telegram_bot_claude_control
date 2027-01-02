"""/ws/term with a real tmux: what the app sees, what it sends, and that a terminal does not notice who comes and goes."""
import asyncio
import contextlib
import json
import os
import time

import pytest
from test_agent_core_world import eventually

from vpc.tests.data.term_files.terms import clients, desk, new, own_shell, rows, shows, text, view  # noqa: F401


def scenario(work):
    def test(tmp_path):
        async def run():
            async with desk() as w:
                await work(w, tmp_path)
        asyncio.run(run())
    test.__name__, test.__doc__ = work.__name__, work.__doc__
    return test


@scenario
async def test_keys_go_in_and_the_picture_comes_out(w, tmp_path):
    term = await new(w, tmp_path, title="build")
    seen = await view(w, term)
    assert seen.said[0] == {"t": "ok", "id": term, "title": "build", "root": False}
    await seen.key("echo ä你-$((6*7))\r".encode())
    await seen.sees("ä你-42".encode())
    await eventually(lambda: (seen.last("state") or {}).get("command") == "bash")
    assert seen.last("state") == {"t": "state", "alternate_on": False, "mouse": False, "command": "bash",
                                  "folder": str(tmp_path), "dead": False, "status": None}
    assert (await rows(w))[0]["viewers"] == 1
    await seen.close()
    await eventually(lambda: clients(w) == 0)
    assert "ä你-42" in await text(w, term)


@scenario
async def test_the_pc_knows_which_terminals_can_be_seen(w, tmp_path):
    """Being connected is not enough: the page says it, for each of its terminals."""
    term, other = await new(w, tmp_path), await new(w, tmp_path)
    seen, beside, behind = await view(w, term), await view(w, term), await view(w, other)
    await eventually(lambda: clients(w) == 3)
    assert w.app.sockets.seen() == set()
    for one, on, left in ((behind, True, {other}), (seen, True, {term, other}), (behind, False, {term}), (beside, True, {term})):
        await one.say(t="seen", on=on)
        await eventually(lambda: w.app.sockets.seen() == left)
    await seen.say(t="seen", on=False)
    await beside.key(b"echo $((6*7))\r")
    await beside.sees(b"42")
    assert w.app.sockets.seen() == {term}                       # the other page of the same terminal still shows it
    await beside.close()
    await eventually(lambda: w.app.sockets.seen() == set())     # also when it goes without a word


@scenario
async def test_the_state_follows_what_runs(w, tmp_path):
    (tmp_path / "in").mkdir()
    term = await new(w, tmp_path)
    seen = await view(w, term)
    await seen.key(b"cd in; printf '\\033[?1049h\\033[?1000h\\033[?1006h'; sleep 30\r")
    await eventually(lambda: (seen.last("state") or {}).get("command") == "sleep", 5)
    assert seen.last("state") == {"t": "state", "alternate_on": True, "mouse": True, "command": "sleep",
                                  "folder": f"{tmp_path}/in", "dead": False, "status": None}
    count = len(seen.said)
    await asyncio.sleep(1.5)
    assert len(seen.said) == count                              # told only when it changes
    await seen.key(b"\x1b[<64;5;5M")                            # a wheel reaches the program that asked for the mouse
    await seen.close()


async def measures(seen, wanted: bytes) -> None:
    """The shell is asked until it has the size: tmux hands a new one on a moment later."""
    for _ in range(40):
        await seen.key(b"stty size\r")
        with contextlib.suppress(AssertionError):
            await seen.sees(wanted, 0.5)
            return
    raise AssertionError(f"{wanted} never came")


@scenario
async def test_the_size_follows_and_nonsense_does_not_break_it(w, tmp_path):
    term = await new(w, tmp_path)
    seen = await view(w, term, cols=80, rows=24)
    await seen.key(b"stty size\r")
    await seen.sees(b"24 80")
    await seen.say(t="resize", cols=44, rows=20)
    await measures(seen, b"20 44")
    await seen.say(t="resize", cols=100_000, rows=-5)           # held between 10 and 500, 5 and 300
    await measures(seen, b"5 500")
    await seen.close()


@pytest.mark.parametrize("bad", ['{"t":"resize"}', "[]", "nonsense", '{"t":"ack","n":"x"}', '{"t":"resize","cols":1e999,"rows":5}',
                                 b"x" * (64 * 1024 + 1), pytest.param("[" * 60_000, id="deeply nested")])
def test_who_talks_nonsense_loses_only_his_view(tmp_path, bad):
    async def run():
        async with desk() as w:
            term = await new(w, tmp_path)
            seen = await view(w, term)
            await (seen.ws.send_bytes(bad) if isinstance(bad, bytes) else seen.ws.send_str(bad))
            await eventually(lambda: seen.over)
            assert seen.last("error")["code"] == "bad_args"
            await eventually(lambda: clients(w) == 0)
            assert not (await rows(w))[0]["dead"]
    asyncio.run(run())


@scenario
async def test_the_questions_of_tmux_never_reach_the_shell(w, tmp_path):
    """tmux asks a new viewer what it is. An answer that came late or twice would be typed."""
    term = await new(w, tmp_path)
    await shows(w, term, "$")
    before = await text(w, term)
    for _ in range(3):
        seen = await view(w, term)
        await asyncio.sleep(0.4)
        for question in (b"\x1b[c", b"\x1b[>c", b"\x1b[>q", b"\x1b]10;?", b"\x1b]11;?", b"\x1b[14t", b"\x1b[18t"):
            assert question not in seen.out
        await seen.close()
    assert await text(w, term) == before


@scenario
async def test_a_flood_with_a_viewer_who_does_not_draw(w, tmp_path):
    """The program runs on, nothing gathers up here, and when he draws again he sees the last screen."""
    term = await new(w, tmp_path)
    seen = await view(w, term)
    seen.draws = False
    await seen.key(b"yes 0123456789 | head -c 50M; echo FER''TIG\r")
    began = time.monotonic()
    await shows(w, term, "FERTIG", 30)
    took = time.monotonic() - began
    assert len(seen.out) < 128 * 1024 + 2 * 64 * 1024 and b"FERTIG" not in seen.out
    seen.draws = True
    await seen.ack()
    await seen.sees(b"FERTIG", 5)
    assert took < 25 and len(seen.out) < 1 << 20
    await seen.close()


@scenario
async def test_ctrl_c_ends_a_flood_at_once(w, tmp_path):
    term = await new(w, tmp_path)
    seen = await view(w, term)
    await seen.key(b"yes\r")
    await asyncio.sleep(1)
    began = time.monotonic()
    await seen.key(b"\x03")
    await seen.key(b"echo sto''pped\r")
    await seen.sees(b"stopped", 5)
    assert time.monotonic() - began < 2
    await seen.close()


@scenario
async def test_every_way_in_which_a_view_ends(w, tmp_path):
    """Closed, torn off, locked: the terminal goes on, and no client of tmux is left."""
    term = await new(w, tmp_path)
    ends = (lambda seen: w.app.spawn(seen.ws.close()), lambda seen: seen.ws._conn.transport.abort(),
            lambda seen: w.b.ws._conn.transport.abort(), lambda seen: w.root.event("lock_all"))
    for number, end in enumerate(ends):
        seen = await view(w, term)
        await seen.key(f"echo {number}-$((6*7))\r".encode())
        await seen.sees(f"{number}-42".encode())
        end(seen)
        await eventually(lambda: seen.over and clients(w) == 0)
        assert not (await rows(w))[0]["dead"]
        w.b = await w.browser(unlocked=True)
    seen = await view(w, term)                                  # and it shows itself as it was
    await seen.sees(b"3-42")
    await seen.close()


@scenario
async def test_it_goes_on_while_the_agent_starts_again(w, tmp_path):
    term = await new(w, tmp_path, title="build")
    seen = await view(w, term)
    await seen.key(b"sleep 1; echo no''ch-da\r")
    await seen.sees(b"sleep 1")
    await w.restart()
    w.b = await w.browser(unlocked=True)
    from vpc.agent.areas import terminal
    w.terms = terminal.of(w.app)
    assert [(row["id"], row["title"]) for row in await rows(w)] == [(term, "build")]
    again = await view(w, term)
    await again.sees(b"noch-da")
    await again.close()


@scenario
async def test_two_look_at_the_same(w, tmp_path):
    term = await new(w, tmp_path)
    phone, computer = await view(w, term, cols=44, rows=20), await view(w, term, cols=150, rows=40)
    await eventually(lambda: clients(w) == 2, 20)       # who attaches after the typing takes the size, and the
    for who in (phone, computer):                       # other then sees only the part around the cursor
        await who.sees(b"$ ")
    await phone.key(b"echo from-$((1+1))\r")
    await computer.sees(b"from-2")
    await phone.sees(b"from-2")
    for who, size in ((computer, b"40 150"), (phone, b"20 44")):        # it takes the size of whoever typed last
        await measures(who, size)
    await phone.close()
    await computer.key(b"echo stays\r")
    await computer.sees(b"stays")
    await computer.close()


def test_from_key_to_picture(tmp_path):
    """The way through agent, tmux and shell alone. What the line to the server adds stands in the report."""
    async def run():
        async with desk() as w:
            term = await new(w, tmp_path)
            seen = await view(w, term)
            await seen.key(b"cat\r")
            await asyncio.sleep(0.5)
            took = []
            for number in range(60):
                letter = bytes([97 + number % 26])
                before = len(seen.out)
                began = time.perf_counter()
                await seen.key(letter)
                while letter not in seen.out[before:]:
                    await asyncio.sleep(0)
                took.append(1000 * (time.perf_counter() - began))
                await asyncio.sleep(0.02)
            took.sort()
            if where := os.environ.get("VPC_MEASURE"):
                with open(where, "a", encoding="utf-8") as file:
                    file.write(json.dumps({"median_ms": round(took[30], 1), "worst_ms": round(took[-1], 1)}) + "\n")
            assert took[30] < 40
            await seen.close()
    asyncio.run(run())
