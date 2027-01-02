"""Which root terminals end by themselves, and what as root holds each together."""

import asyncio

import pytest

from vpc.root.verbs import terminals, termview
from vpc.tests.data.root_verbs.terminals import SIZE, View, attached, ended, new, shows, text, types, world  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Wire


@scenario
async def test_an_idle_shell_ends_after_half_an_hour(world, tmp_path):
    async with world() as it:
        idle, busy = await new(it, tmp_path), await new(it, tmp_path)
        await types(it, busy, "sleep 300")
        await shows(it, busy, "sleep 300")
        for _ in range(50):
            if [row["command"] for row in await it.op("read", what="terms")].count("sleep"):
                break
            await asyncio.sleep(0.1)
        it.pass_time(1700)
        await termview.sweep(it.core)
        assert len(await it.op("read", what="terms")) == 2
        it.pass_time(150)
        await termview.sweep(it.core)
        assert [row["id"] for row in await it.op("read", what="terms")] == [busy]
        assert ["systemctl", "stop", f"vpcterm-{idle}.scope"] in it.argvs()


@scenario
async def test_not_while_somebody_looks(world, tmp_path):
    async with world() as it, Wire(it) as wire:
        phone, term = await it.ready(), await new(it, tmp_path, title="build")
        view = await attached(it, phone, term, wire)
        await view.until(lambda: view.said and b"$ " in view.out)
        await asyncio.sleep(0.3)  # what bash runs as it starts has ended
        it.pass_time(1900)
        await termview.sweep(it.core)
        assert len(await it.op("read", what="terms")) == 1


@scenario
async def test_how_a_terminal_ended_is_known_at_once(world, tmp_path):
    """tmux 3.2a can lose the signal that a program has ended, and says how only once another child of it ends."""
    async with world() as it:
        for _ in range(8):
            term = await new(it, tmp_path)
            await types(it, term, "exit 3")
            assert (await ended(it, term))["status"] == 3
            await it.verb("term.root.close", {"id": term, "everything": False})


@scenario
async def test_idle_is_not_measured_by_the_time_of_day(world, tmp_path, monkeypatch):
    async with world() as it:
        await shows(it, await new(it, tmp_path), "$")
        await termview.sweep(it.core)
        wall = it.core.clock.wall
        monkeypatch.setattr(it.core.clock, "wall", lambda: wall() + 86400)
        await termview.sweep(it.core)
        assert len(await it.op("read", what="terms")) == 1  # a clock set a day ahead ends nothing
        monkeypatch.setattr(it.core.clock, "wall", lambda: wall() - 86400)
        it.pass_time(1900)
        await termview.sweep(it.core)
        assert await it.op("read", what="terms") == []  # and one set back keeps no root shell for a day


@scenario
async def test_one_that_does_not_end_keeps_no_other_open(world, tmp_path):
    async with world() as it:
        for _ in range(2):
            await shows(it, await new(it, tmp_path), "$")
        first = (await it.op("read", what="terms"))[0]["id"]
        it.answer([{"argv": ["systemctl", "stop", f"vpcterm-{first}.scope"], "rc": 1, "err": "Failed.\n"}])
        it.pass_time(1900)
        await termview.sweep(it.core)
        assert await it.op("read", what="terms") == []


@scenario
async def test_a_scope_that_would_not_stop_is_tried_again(world, tmp_path, monkeypatch):
    monkeypatch.setattr(termview, "SWEEP", 0.05)
    async with world() as it:
        await new(it, tmp_path)
        lost = "vpcterm-t0123abcd.scope"
        it.answer([{"argv": ["systemctl", "list-units"], "out": f"{lost} loaded active running x\n"}])
        await it.settle(lambda: it.argvs().count(["systemctl", "stop", lost]) >= 2)


@scenario
async def test_a_close_that_is_cut_off_still_stops_the_scope(world, tmp_path, monkeypatch):
    """The lock or a lost line cancels the verb. What was started in the terminal must not live on unseen."""
    async with world() as it:
        term = await new(it, tmp_path)
        begun, done = [], []

        async def slow(argv, *more, **given):
            begun.append(argv)
            await asyncio.sleep(0.3)
            done.append(argv)
            return 0, "", ""

        monkeypatch.setattr(it.core, "run", slow)
        closing = asyncio.ensure_future(it.verb("term.root.close", {"id": term, "everything": True}))
        await it.settle(lambda: begun)
        closing.cancel()
        await asyncio.wait({closing})
        await it.settle(lambda: done == [["systemctl", "stop", f"vpcterm-{term}.scope"]])


@scenario
async def test_what_ended_well_goes_and_what_ended_with_an_error_stays(world, tmp_path):
    async with world() as it:
        well, badly = await new(it, tmp_path), await new(it, tmp_path)
        await types(it, well, "exit")
        await types(it, badly, "exit 3")
        for _ in range(80):
            if all(row["dead"] for row in await it.op("read", what="terms")):
                break
            await asyncio.sleep(0.1)
        await termview.sweep(it.core)
        (row,) = await it.op("read", what="terms")
        assert row["id"] == badly and row["status"] == 3


@scenario
async def test_the_name_of_a_folder_cannot_forge_a_row(world, tmp_path):
    """tmux prints it as it is, line breaks too. Here it says that another terminal has ended well, so that the next
    look would end it, and that its own is gone."""
    async with world() as it:
        other = await new(it, tmp_path, title="build")
        ended = "\t".join([other, "eyJ0aXRsZSI6ICJ4In0=", "1", "1", "1", "0", "1", "0", "0", "0", "1", "x"])
        trap = tmp_path / f"a\n{ended}\tb"
        trap.mkdir()
        term = await new(it, trap, title="trap")
        listed = await it.op("read", what="terms")
        rows = {row["id"]: row for row in listed}
        assert len(listed) == 2 and not rows[other]["dead"] and rows[other]["title"] == "build"
        assert rows[term]["folder"] == str(trap) and rows[term]["title"] == "trap"
        await termview.sweep(it.core)
        assert len(await it.op("read", what="terms")) == 2


@scenario
async def test_terminals_outlive_vpc_root_and_what_lost_its_terminal_is_ended(world, tmp_path):
    async with world() as it:
        term = await new(it, tmp_path, title="build")
        lost = "vpcterm-t0123abcd.scope"
        listed = "".join(
            f"{name} loaded active running x\n" for name in (f"vpcterm-{term}.scope", lost, "vpcterm-x.scope")
        )
        it.answer([{"argv": ["systemctl", "list-units"], "out": listed}])
        await it.again()
        await it.settle(lambda: ["systemctl", "stop", lost] in it.argvs())
        assert [argv for argv in it.argvs() if argv[:2] == ["systemctl", "stop"]] == [["systemctl", "stop", lost]]
        assert [row["title"] for row in await it.op("read", what="terms")] == ["build"]


@scenario
async def test_a_server_that_does_not_answer_ends_no_terminal(world, tmp_path, capfd):
    async with world() as it:
        (tmp_path / "x").touch()
        it.core.config.term_socket = str(tmp_path / "x")
        it.answer([{"argv": ["systemctl", "list-units"], "out": "vpcterm-t0123abcd.scope loaded active running x\n"}])
        with pytest.raises(terminals.VpcError):
            await termview._orphans(it.core)
        assert ["systemctl", "stop", "vpcterm-t0123abcd.scope"] not in it.argvs()


@scenario
async def test_what_does_not_end_is_told(world, tmp_path):
    async with world() as it:
        term = await new(it, tmp_path)
        it.answer([{"argv": ["systemctl", "stop"], "rc": 1, "err": "Failed to stop: Timeout\n"}])
        assert "Timeout" in (await refused(it.verb("term.root.close", {"id": term, "everything": False}), "failed")).msg
        term = await new(it, tmp_path)
        it.answer([{"argv": ["systemctl", "stop"], "rc": 5, "err": "Unit not loaded.\n"}])
        await it.verb("term.root.close", {"id": term, "everything": False})


# as root: the scopes


def test_the_scope_of_a_terminal():
    # TimeoutStopSec: else closing waits 90 s for a program that ignores being asked, as long as the app waits
    line = ["/usr/bin/systemd-run", "--scope", "--collect", "--quiet", "--unit=vpcterm-t1", "-p", "TimeoutStopSec=10"]
    assert terminals.scope("vpcterm-t1.scope", 249) == [*line, "--"]
    assert terminals.scope("vpcterm-t1.scope", 259) == [*line, "-p", "OOMPolicy=continue", "--"]
    assert terminals.LOGIN[:3] == ["/usr/bin/env", "-i", "HOME=/root"] and terminals.LOGIN[-2:] == ["/bin/bash", "-l"]


@scenario
async def test_as_root_the_server_and_each_terminal_get_their_own(world, tmp_path, monkeypatch):
    """The commands of the real run, seen before they start: here nobody may make a scope of the system."""
    async with world() as it:
        seen = []

        async def really(core, argv, input=None):
            seen.append(argv)
            return (1 if "display-message" in argv else 0), "", ""

        async def run(argv, **more):
            return 0, "systemd 259 (259.9-0ubuntu0.1)\n", ""

        monkeypatch.setattr(terminals, "_really", really)
        monkeypatch.setattr(it.core, "run", run)
        it.core.config.record = False
        term = (await terminals.new(it.core.context(None, "x"), {"folder": str(tmp_path), **SIZE}, {}))["id"]
        start, made = seen[1:]
        tmux = ["/usr/bin/tmux", "-u", "-S", it.core.config.term_socket, "-f", str(terminals.CONF)]
        assert start[4].startswith("--unit=vpc-term-server-") and start[-7:] == [*tmux, "start-server"]
        begin = made.index("/usr/bin/systemd-run")
        assert made[begin : made.index(";")] == [*terminals.scope(f"vpcterm-{term}", 259), *terminals.LOGIN]
        it.core.config.record = True
