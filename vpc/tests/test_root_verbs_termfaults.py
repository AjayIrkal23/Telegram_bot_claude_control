"""term.root.* when tmux does not answer as it should, and names that hold letters or emoji together."""

import pytest

from vpc.root.verbs import terminals
from vpc.tests.data.root_verbs.terminals import SIZE, new, world  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401


def tmux_says(monkeypatch, answer):
    """answer(argv) -> (rc, what tmux says on its error output). -> every command that was asked for."""
    seen = []

    async def really(core, argv, input=None):
        seen.append(argv)
        rc, err = answer(argv)
        return rc, "", err

    monkeypatch.setattr(terminals, "_really", really)
    return seen


@pytest.mark.parametrize("said", ["no server running on /x", "no current target", "server exited", "lost server"])
@scenario
async def test_a_server_without_terminals_has_none(world, tmp_path, monkeypatch, said):
    async with world() as it:
        (tmp_path / "sock").touch()
        it.core.config.term_socket = str(tmp_path / "sock")
        tmux_says(monkeypatch, lambda argv: (1, said))
        assert await terminals.rows(it.core) == []


@scenario
async def test_any_other_fault_is_not_taken_for_no_terminals(world, tmp_path, monkeypatch):
    """The page forgets a terminal of which it hears that it is gone."""
    async with world() as it:
        (tmp_path / "sock").touch()
        it.core.config.term_socket = str(tmp_path / "sock")
        tmux_says(monkeypatch, lambda argv: (1, "error connecting to /x (Permission denied)"))
        with pytest.raises(terminals.VpcError) as told:
            await terminals.rows(it.core)
        assert told.value.code == "failed"


@scenario
async def test_one_without_a_session_left_is_closed_to_whoever_asks(world, monkeypatch):
    async with world() as it:
        tmux_says(monkeypatch, lambda argv: (1, "no current target"))
        with pytest.raises(terminals.VpcError) as told:
            await terminals.tmux(it.core, "rename-session")
        assert told.value.code == "not_found"


@pytest.mark.parametrize("said, tries", [("server exited", 3), ("lost server", 3), ("bad size", 1)])
@scenario
async def test_a_server_that_is_just_going_is_asked_for_anew(world, tmp_path, monkeypatch, said, tries):
    async with world() as it:
        fails = [said] * 2 if tries == 3 else [said]

        def answer(argv):
            if "new-session" in argv and fails:
                return 1, fails.pop()
            return (1 if "display-message" in argv else 0), ""  # no server: one is started each time

        seen = tmux_says(monkeypatch, answer)
        asked = it.verb("term.root.new", {"folder": str(tmp_path), **SIZE})
        if tries == 1:
            await refused(asked, "failed")
        else:
            assert (await asked)["id"]
        assert len([argv for argv in seen if "new-session" in argv]) == tries
        assert len([argv for argv in seen if "start-server" in argv]) == tries


@scenario
async def test_a_title_keeps_what_holds_letters_and_emoji_together(world, tmp_path):
    name = "\u0915\u094d\u200d\u0937 \U0001f469\u200d\U0001f4bb"
    folder = tmp_path / name
    folder.mkdir()
    async with world() as it:
        term = await new(it, folder)
        assert (await it.op("read", what="terms"))[0]["title"] == name
        await it.verb("term.root.rename", {"id": term, "title": "\u200c" + name})
        await refused(it.verb("term.root.rename", {"id": term, "title": "\u200c\u200d"}), "bad_args")
