"""term.root.*, the stream of a root terminal and the read `terms`. tmux is real, on a socket of the test's own, as its
own user and without a scope (contracts 2); what a scope adds is looked at as commands."""

import asyncio
import json
import os

import pytest

from vpc.root.verbs import terminals
from vpc.tests.data.root_verbs.terminals import (SIZE, View, attached, ended, new, runs, shows, text,  # noqa: F401
                                               types, world)
from vpc.tests.fixtures.rootdevices import PIN  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401


@scenario
async def test_new_history_paste_rename_list_close(world, tmp_path):
    async with world() as it:
        term = await new(it, tmp_path, title="build")
        await shows(it, term, "$")  # its prompt: before that it is still env, on the way to bash
        (row,) = await it.op("read", what="terms")
        assert row == {
            "id": term,
            "title": "build",
            "root": True,
            "folder": str(tmp_path),
            "command": "bash",
            "created": row["created"],
            "dead": False,
            "status": None,
            "viewers": 0,
        }
        await types(it, term, "echo $((6*7))-$HOME-$TERM; tput cols")
        await shows(it, term, "42-/root-tmux-256color\n100")
        await it.verb("term.root.rename", {"id": term, "title": "other; #(id)"})
        assert (await it.op("read", what="terms"))[0]["title"] == "other; #(id)"
        await it.verb("term.root.close", {"id": term, "everything": False})
        assert await it.op("read", what="terms") == []
        assert it.argvs()[-1] == ["systemctl", "stop", f"vpcterm-{term}.scope"]
        for act, more in (("close", {"everything": True}), ("history", {"lines": 1}), ("attach", SIZE)):
            await refused(it.verb(f"term.root.{act}", {"id": term, **more}), "not_found")
        assert oct(os.stat(it.core.config.term_socket).st_mode & 0o677) == "0o600"


@scenario
async def test_nothing_of_the_service_is_in_the_shell(world, tmp_path, monkeypatch):
    monkeypatch.setenv("VPC_LEAK", "GEHEIM")
    async with world() as it:
        term = await new(it, tmp_path)
        await types(it, term, "env | sort; echo END")
        await shows(it, term, "\nEND")
        seen = await text(it, term)
        assert "GEHEIM" not in seen and "\nTMUX" not in seen and "HOME=/root" in seen  # no TMUX or TMUX_PANE
        assert "CLAUDE_CODE_TMUX_TRUECOLOR=1" in seen  # else Claude Code draws with 256 colours inside tmux


@scenario
async def test_a_paste_into_an_ended_terminal_ends_nothing(world, tmp_path):
    """tmux 3.2a dies of a paste into a pane that has ended, and every root terminal with it."""
    async with world() as it:
        other, over = await new(it, tmp_path), await new(it, tmp_path)
        await types(it, over, "exit 3")
        await ended(it, over)
        await refused(it.verb("term.root.paste", {"id": over, "text": "GEHEIM"}), "refused")
        assert {row["id"] for row in await it.op("read", what="terms")} == {other, over}
        await types(it, other, "echo $((6*7))")
        await shows(it, other, "\n42")
        assert "GEHEIM" not in await terminals.tmux(it.core, "list-buffers")


@pytest.mark.parametrize(
    "act, more", [("paste", {"text": "GEHEIM"}), ("history", {"lines": 5}), ("rename", {"title": "x"})]
)
@scenario
async def test_one_that_another_device_closes_in_that_moment(world, tmp_path, monkeypatch, act, more):
    """He reads what has happened, and not what tmux calls it."""
    async with world() as it:
        _, term = await new(it, tmp_path), await new(it, tmp_path)
        row = await terminals.find(it.core, term)
        await it.verb("term.root.close", {"id": term, "everything": False})

        async def find(core, term):
            return row

        monkeypatch.setattr(terminals, "find", find)
        await refused(it.verb(f"term.root.{act}", {"id": term, **more}), "not_found")
        assert await terminals.tmux(it.core, "list-buffers") == ""


@pytest.mark.parametrize(
    "name", ["a b ;#(touch PWNED)", "ends;", "#{pid}", "-x", "\u00e9 'q' \"d\" $(id)", "~", "a\nb\u202ecod",
             "#[x]", "##[x"]
)
@scenario
async def test_a_folder_is_only_a_folder(world, tmp_path, monkeypatch, name):
    monkeypatch.chdir(tmp_path)  # else a shell that lands elsewhere would leave its file in the repository
    folder = tmp_path / name
    folder.mkdir()
    async with world() as it:
        term = await new(it, folder)
        (row,) = await it.op("read", what="terms")
        # its own name, as the user's terminals have it, on one line and without what turns the text around
        assert row["folder"] == str(folder) and row["title"] == name.replace("\n", " ").replace("\u202e", " ")
        await types(it, term, "touch here")
        await it.settle(lambda: (folder / "here").exists(), 8)
        assert not [p for p in tmp_path.rglob("PWNED")]


@pytest.mark.parametrize("folder", ["/nowhere/at/all", "/etc/passwd"])
@scenario
async def test_a_folder_that_is_none(world, folder):
    async with world() as it:
        await refused(it.verb("term.root.new", {"folder": folder, **SIZE}), "not_found")
        assert await it.op("read", what="terms") == []


@scenario
async def test_at_most_eight(world, tmp_path):
    async with world() as it:
        for _ in range(8):
            await new(it, tmp_path)
        await refused(it.verb("term.root.new", {"folder": str(tmp_path), **SIZE}), "busy")


@scenario
async def test_at_most_eight_also_when_asked_at_once(world, tmp_path):
    async with world() as it:
        asked = await asyncio.gather(*(new(it, tmp_path) for _ in range(11)), return_exceptions=True)
        assert sorted(getattr(one, "code", "made") for one in asked) == ["busy"] * 3 + ["made"] * 8
        assert len(await it.op("read", what="terms")) == 8


@scenario
async def test_closed_by_two_devices_at_once(world, tmp_path):
    async with world() as it:
        term = await new(it, tmp_path)
        close = lambda: it.verb("term.root.close", {"id": term, "everything": False})  # noqa: E731
        answers = await asyncio.gather(close(), close(), return_exceptions=True)
        assert all(one is None or one.code == "not_found" for one in answers), answers
        assert await it.op("read", what="terms") == []


@pytest.mark.parametrize("term",["", "t123", "t0000000g", "=", "t00000000", "*", "t00000000:"])
@scenario
async def test_ids_that_are_none(world, tmp_path, term):
    async with world() as it:
        await new(it, tmp_path)
        for act, more in (
            ("attach", SIZE),
            ("history", {"lines": 1}),
            ("paste", {"text": "x"}),
            ("rename", {"title": "x"}),
            ("close", {"everything": True}),
        ):
            await refused(it.verb(f"term.root.{act}", {"id": term, **more}), "not_found")
        assert len(await it.op("read", what="terms")) == 1


@scenario
async def test_a_paste_types_no_keys(world, tmp_path):
    """An escape could end the paste and go on as typed keys; ^C and ^D are keys too."""
    async with world() as it:
        term = await new(it, tmp_path)
        await shows(it, term, "$")          # its prompt: a start script may drop what was typed before
        await types(it, term, "cat -A")
        await runs(it, term, "cat")
        await types(it, term, "a\x1b[201~b\x03c\x04d\x9be\tf\x7fg\r\nzwei")
        await shows(it, term, "\nzwei$")
        assert "a[201~bcde^Ifg$\n" in await text(it, term)  # as cat got it: one tab, no other key


@scenario
async def test_what_is_typed_stands_in_no_log(world, tmp_path):
    async with world() as it:
        phone = await it.ready()
        args = {"folder": str(tmp_path), **SIZE}
        term = (await phone.act("term.root.new", args, seal=phone.seal(pin=PIN)))["result"]["id"]
        await phone.act("term.root.paste", {"id": term, "text": "echo GEHEIM"})
        assert [line["detail"]["act"] for line in it.audit("act")] == ["term.root.new", "term.root.paste"]
        assert "GEHEIM" not in str(it.audit()) and "GEHEIM" not in str(it.argvs())


@scenario
async def test_none_opens_without_a_fresh_proof_or_while_locked(world, tmp_path):
    """Whoever has the unlocked phone in his hand gets no new root shell; one that is open wants him unlocked."""
    async with world() as it:
        phone, args = await it.ready(), {"folder": str(tmp_path), **SIZE}
        await refused(phone.act("term.root.new", args), "need_pin")
        await refused(phone.act("term.root.new", args, seal=phone.seal(pin="wrong-1")), "wrong_pin")
        assert await it.op("read", what="terms") == []
        term = (await phone.act("term.root.new", args, seal=phone.seal(pin=PIN)))["result"]["id"]
        await refused(phone.act("term.root.new", args), "need_pin")  # the proof was for that one
        assert (await phone.act("term.root.attach", {"id": term, **SIZE}))["result"]["attach"]
        await phone.act("auth.lock")
        await refused(phone.act("term.root.new", args, seal=phone.seal(pin=PIN)), "locked")
        await refused(phone.act("term.root.attach", {"id": term, **SIZE}), "locked")
        assert [row["id"] for row in await it.op("read", what="terms")] == [term]


@scenario
async def test_a_long_history_fits_into_one_message(world, tmp_path):
    async with world() as it:
        term = await new(it, tmp_path, cols=500, rows=5)
        await types(it, term, "yes $(printf '\u00e9%.0s' {1..400}) | head -9000; echo END")
        await shows(it, term, "\nEND", 20)
        found = await it.verb("term.root.history", {"id": term, "lines": 10000})
        assert len(json.dumps(found)) < 4 << 20 and "\nEND" in found["text"] and len(found["text"]) > 300000
        assert found["text"].split("\n", 1)[0] == "\u00e9" * 400  # it begins with a whole line


@scenario
async def test_a_history_of_emoji_fits_too(world, tmp_path):
    """In a message of the socket each of them is twelve bytes long."""
    async with world() as it:
        term = await new(it, tmp_path, cols=500, rows=5)
        await types(it, term, "yes $(printf '\U0001f600%.0s' {1..200}) | head -9000; echo END")
        await shows(it, term, "\nEND", 20)
        found = await it.verb("term.root.history", {"id": term, "lines": 10000})
        assert 3 << 20 < len(json.dumps(found)) < 4 << 20 and "\nEND" in found["text"]
        assert found["text"].split("\n", 1)[0] == "\U0001f600" * 200
