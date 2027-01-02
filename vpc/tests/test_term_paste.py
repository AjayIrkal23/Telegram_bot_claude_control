"""A paste that meets the end of its terminal. And that nothing of what he pastes, which may be a password, stays in tmux."""
import asyncio

import pytest
from test_term_view import scenario

from vpc.agent.term import claude
from vpc.common.protocol import VpcError
from vpc.tests.data.term_files.terms import new, own_shell, shows  # noqa: F401


@scenario
async def test_a_paste_that_comes_too_late_does_not_take_the_other_sessions_along(w, tmp_path):
    """tmux 3.2a dies of a paste into a pane that has ended, and with it every session of that server: also every
    session of Claude. And the name of one may hold what a folder can."""
    bot = claude.server()                                       # the test's own
    live, over = "rc-a b;'c", 'rc-d "e'
    await bot("new-session", "-d", "-s", live, "cat", ";", "set-option", "-g", "-w", "remain-on-exit", "on",
              ";", "new-session", "-d", "-s", over, "true")
    while not any(pane["session_name"] == over and pane["pane_dead"] == "1" for pane in await bot.panes()):
        await asyncio.sleep(0.05)
    with pytest.raises(VpcError) as refused:                    # as one who looked a moment before it ended
        await bot.paste(over, "too late")
    assert refused.value.code == "refused" and await bot("list-buffers") == ""
    await bot.paste(live, "hello")
    while "hello" not in await bot("capture-pane", "-p", "-t", f"={live}:"):
        await asyncio.sleep(0.05)
    assert await bot("list-buffers") == ""


@scenario
async def test_closed_in_the_middle_of_a_paste(w, tmp_path):
    """The text lies in the server already when its terminal goes."""
    term, real = await new(w, tmp_path), w.terms.tmux.run
    await shows(w, term, "$")

    async def run(*args, **more):
        if args[0] == "if-shell":
            assert (await real("list-buffers"))[1]
            await real("kill-session", "-t", f"={term}")
        return await real(*args, **more)
    w.terms.tmux.run = run
    with pytest.raises(VpcError) as refused:
        await w.terms.tmux.paste(term, "a password")
    assert refused.value.code == "not_found" and (await real("list-buffers"))[1] == ""
