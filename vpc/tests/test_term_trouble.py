"""The bad cases: a full disk, a closed folder, two at once, a vpc-root that says nothing, a clock that was set."""
import asyncio
import errno
import os
import time
from unittest.mock import patch

import pytest
from test_term_view import scenario

import sessions
from vpc.agent.areas import terminal
from vpc.agent.term import claude, folders, idle
from vpc.common.protocol import VpcError
from vpc.tests.data.term_files.terms import SIZE, do, new, own_shell, refused, rows, shows, view  # noqa: F401


@scenario
async def test_a_full_disk_does_not_lose_the_terminal(w, tmp_path):
    def full(path, data):
        raise OSError(errno.ENOSPC, "No space left on device")
    real, folders.write_json = folders.write_json, full
    try:
        term = await new(w, tmp_path)
    finally:
        folders.write_json = real
    assert [row["id"] for row in await rows(w)] == [term]


@scenario
async def test_a_project_folder_that_is_closed_leaves_the_others(w, tmp_path):
    shut, loop, open_ = tmp_path / "shut", tmp_path / "loop", tmp_path / "open"
    (open_ / "one").mkdir(parents=True)
    loop.symlink_to(loop)                       # as a disk that is gone: an error that says neither "not there" nor "closed"
    shut.mkdir()
    shut.chmod(0)
    try:
        w.app.config["projects_roots"] = [str(shut), str(loop), str(open_)]
        assert (await do(w, "term.folders"))["projects"] == [{"name": "one", "path": f"{open_}/one"}]
    finally:
        shut.chmod(0o700)


def test_two_new_terminals_at_once_note_both_folders(tmp_path, monkeypatch):
    real = folders.read_json

    def slow(path, default):
        found = real(path, default)
        time.sleep(0.02)                        # as long as another one needs to read the same
        return found
    monkeypatch.setattr(folders, "read_json", slow)

    async def run():
        await asyncio.gather(*(asyncio.to_thread(folders.remember, str(tmp_path), f"/p/{n}") for n in range(8)))
    asyncio.run(run())
    assert sorted(real(f"{tmp_path}/terms.json", {})["recent"]) == [f"/p/{n}" for n in range(8)]


@scenario
async def test_a_vpc_root_that_says_nothing_does_not_hold_the_list(w, tmp_path):
    term = await new(w, tmp_path)
    real, wait = w.app.root.call, terminal.ROOT_WAIT

    async def silent(op, timeout=30, **fields):
        if op == "read":
            await asyncio.sleep(30)
        return await real(op, timeout=timeout, **fields)
    w.app.root.call, terminal.ROOT_WAIT = silent, 0.2
    try:
        began = time.monotonic()
        assert [row["id"] for row in await rows(w)] == [term] and time.monotonic() - began < 3
    finally:
        w.app.root.call, terminal.ROOT_WAIT = real, wait


@scenario
async def test_a_title_is_one_line_that_can_be_seen(w, tmp_path):
    folder = tmp_path / "a\nb\tc\u202e"
    folder.mkdir()
    await new(w, folder)
    assert (await rows(w))[0]["title"] == "a b c"


@scenario
async def test_a_title_may_hold_what_joins_letters_and_emoji(w, tmp_path):
    """An emoji of a person at work and some words of Kannada and Hindi hold a sign that Python calls not printable."""
    worker, kannada = "\U0001f468\u200d\U0001f4bb build", "\u0cb0\u0ccd\u200d\u0caf"
    folder = tmp_path / kannada
    folder.mkdir()
    term = await new(w, folder)
    assert (await rows(w))[0]["title"] == kannada
    await do(w, "term.rename", id=term, title=worker)
    for bad in ("", " \u200d ", "a\nb", "\u202eabc", "a\x1b[31m"):          # nothing to see, two lines, turned around
        assert (await refused(w, "term.rename", id=term, title=bad))["code"] == "bad_args"
    assert (await rows(w))[0]["title"] == worker


@scenario
async def test_the_title_of_a_session_of_claude_is_one_line_too(w, tmp_path):
    folder = tmp_path / "a\nb\u202ec"
    folder.mkdir()
    name = (await sessions.start(folder, ["cat"])).name
    assert (await view(w, f"c{claude.key(name)}")).said[0]["title"] == "a b c"


@scenario
async def test_a_tmux_that_cannot_be_asked_does_not_mean_that_all_are_closed(w, tmp_path):
    """The page forgets a terminal that is said to be closed. This one is there, and tmux only refuses for a moment."""
    term = await new(w, tmp_path)
    seen = await view(w, term)
    await seen.sees(b"$")
    os.chmod(f"{w.dir}/term.sock", 0)
    try:
        await asyncio.sleep(2.5)                                # two looks of the view at the least
        assert (await refused(w, "term.attach", id=term, **SIZE))["code"] == "failed"
        with pytest.raises(VpcError):
            await rows(w)
    finally:
        os.chmod(f"{w.dir}/term.sock", 0o700)
    assert seen.last("exit") is None and not seen.over
    await seen.key(b"echo $((6*7))\r")
    await seen.sees(b"42")
    assert [row["id"] for row in await rows(w)] == [term]
    await seen.close()


@scenario
async def test_closed_in_that_moment_is_said_in_words(w, tmp_path):
    """tmux says "no such session: =t…:" and "no current target"."""
    for others in (0, 1):
        for act, more in (("history", {"lines": 5}), ("paste", {"text": "x"}), ("rename", {"title": "y"})):
            term, real = await new(w, tmp_path), w.terms.find

            async def find(which, real=real):
                row = await real(which)
                await w.terms.end(which)
                return row
            w.terms.find = find
            try:
                answer = await refused(w, f"term.{act}", id=term, **more)
            finally:
                w.terms.find = real
            assert (answer["code"], answer["msg"]) == ("not_found", "That terminal has been closed."), (others, act)
        await new(w, tmp_path)


@scenario
async def test_what_stays_wrong_is_told_once(w, tmp_path):
    """Else a PC without tmux writes the same error into its log every minute, for ever."""
    told, real = [], w.terms.rows

    async def broken():
        raise VpcError("not_supported", "tmux is not installed here.")
    w.terms.rows = broken
    with patch.object(idle.log, "exception", lambda *said: told.append(said)):
        for _ in range(4):
            w.later(idle.EVERY + 1)
            await asyncio.sleep(0.3)
        assert len(told) == 1
        w.terms.rows = real
        w.later(idle.EVERY + 1)
        await asyncio.sleep(0.5)
        w.terms.rows = broken
        w.later(idle.EVERY + 1)
        await asyncio.sleep(0.5)
        assert len(told) == 2                                   # it had worked in between


@scenario
async def test_closed_twice_at_once_is_closed(w, tmp_path):
    term = await new(w, tmp_path)
    await asyncio.gather(w.terms.end(term), w.terms.end(term))
    assert await rows(w) == []
    assert (await w.b.req("term.close", id=term, everything=True))["code"] == "not_found"


@scenario
async def test_a_session_that_somebody_else_made_there_is_not_his(w, tmp_path):
    """Whoever sits at the PC can start one on this server. The page only knows ids of its own form."""
    term = await new(w, tmp_path)
    meta = (await w.terms.tmux("show-options", "-v", "-t", f"={term}:", "@meta")).strip()
    for name in ("c0123456789", "t123", f"{term} x"):
        await w.terms.tmux("new-session", "-d", "-s", name, "cat", ";", "set-option", "-t", f"={name}:", "@meta", meta)
    assert [row["id"] for row in await rows(w)] == [term]


@scenario
async def test_a_look_that_began_earlier_does_not_hide_a_new_terminal(w, tmp_path):
    """Else its viewer is told at once that it is gone."""
    real, looked, go = w.terms.tmux.panes, asyncio.Event(), asyncio.Event()

    async def late():
        w.terms.tmux.panes = real
        found = await real()
        looked.set()
        await go.wait()
        return found
    w.terms.tmux.panes = late
    early = asyncio.ensure_future(w.terms.rows())
    await looked.wait()
    term = await w.terms.new(str(tmp_path), None, **SIZE, desktop={})
    await w.terms.rows()
    go.set()
    await early
    assert [row["id"] for row in await w.terms.glance()] == [term]


@scenario
async def test_one_that_cannot_be_closed_does_not_keep_the_others(w, tmp_path):
    for _ in range(2):
        await shows(w, await new(w, tmp_path), "$")             # a shell that still starts is not alone yet
    first, second = [row["id"] for row in await rows(w)]        # in the order of the sweep
    real = w.terms.alone

    async def alone(row):
        if row["id"] == first:
            raise OSError("cannot be asked")
        return await real(row)
    w.terms.alone = alone
    await idle.sweep(w.terms, time.time() + 2 * idle.IDLE)
    assert [row["id"] for row in await rows(w)] == [first] and second != first


@scenario
async def test_a_clock_that_is_set_forward_closes_nothing_at_once(w, tmp_path):
    """tmux has noted times of the old clock. What was used a minute ago is not a day old because the date changed."""
    await shows(w, await new(w, tmp_path), "$")
    real, ahead = w.app.clock.now, [0.0]
    w.app.clock.now = lambda: real() + ahead[0]
    ahead[0] = 3 * 86400
    w.later(2 * idle.EVERY)
    await asyncio.sleep(0.5)
    assert len(await rows(w)) == 1
    w.later(idle.IDLE + idle.EVERY)             # and from then on a day is a day again
    for _ in range(100):
        if not await rows(w):
            return
        await asyncio.sleep(0.05)
    raise AssertionError("it was never closed")
