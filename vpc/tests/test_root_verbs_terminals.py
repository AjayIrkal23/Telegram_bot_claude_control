"""term.root.*, the stream of a root terminal and the read `terms`. tmux is real, on a socket of the test's own, as its
own user and without a scope (contracts 2); what a scope adds is looked at as commands."""

import json
import os

import pytest

from vpc.tests.data.root_verbs.terminals import SIZE, View, attached, new, shows, text, types, world  # noqa: F401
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
        assert "GEHEIM" not in seen and "TMUX" not in seen and "HOME=/root" in seen


@pytest.mark.parametrize("name", ["a b ;#(touch PWNED)", "ends;", "#{pid}", "-x", "\u00e9 'q' \"d\" $(id)", "~"])
@scenario
async def test_a_folder_is_only_a_folder(world, tmp_path, name):
    folder = tmp_path / name
    folder.mkdir()
    async with world() as it:
        term = await new(it, folder)
        (row,) = await it.op("read", what="terms")
        assert row["folder"] == str(folder) and row["title"] == str(folder)[-60:]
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


@pytest.mark.parametrize("term", ["", "t123", "t0000000g", "=", "t00000000", "*", "t00000000:"])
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
        await types(it, term, "cat -A")
        await shows(it, term, "cat -A\n")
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
