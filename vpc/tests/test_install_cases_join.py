"""The joined PCs on their test machines, without a machine: the second one is set up anew over itself, and its line is
made slow."""
import asyncio
import importlib
import subprocess
from types import SimpleNamespace

import pytest
from test_install_cases import nothing_there  # noqa: F401 - the fixture

join = importlib.import_module("vpc.tests.machines.cases.join")


def test_a_second_pc_that_is_set_up_anew_is_still_the_same_one(nothing_there, monkeypatch):  # noqa: F811
    """28.6: a removal keeps host, key and PIN, so the first PC knows it again, and the setup takes no second PIN."""
    words, given_to_setup = [], []

    async def apt(m, line):
        words.append(line)

    async def setup(world, *_, m=None, given=None):
        given_to_setup.append(given)

    async def opened(*_, **__):
        return None
    monkeypatch.setattr(join, "apt", apt)
    monkeypatch.setattr(join, "setup", setup)
    monkeypatch.setattr(join.flows, "opened", opened)
    asyncio.run(join.second_pc(nothing_there))
    asyncio.run(join.second_pc(nothing_there))
    assert words == ["remove docketrun-assist"]                 # not `purge`, which would forget who it was
    assert ["pin" in given for given in given_to_setup] == [True, False]


def test_what_the_setup_is_given_is_on_the_disk_before_a_case_cuts_the_power(nothing_there, monkeypatch):
    ran = []

    async def sh(m, command, *_, **__):
        ran.append(command)
        return ""
    monkeypatch.setattr(join.flows, "sh", sh)
    asyncio.run(join.flows.opened(nothing_there))
    assert ran[-1] == "sync"


class Chat:
    """The page about his file: with the second PC from the Refresh number `after` on (0: at once)."""

    def __init__(self, after: int):
        self.after, self.asked, self.sent, self.taps = after, [], [{"message_id": 5}], []

    def draw(self):
        there = ["Save on studio"] if sum(tap == "↻ Refresh" for tap in self.taps) >= self.after else []
        rows = [[{"text": label, "callback_data": label}] for label in ("Save on benchbox", *there, "↻ Refresh")]
        self.asked.append((0, "editmessagetext", {"text": "Where to?", "reply_markup": {"inline_keyboard": rows}}))

    def give(self, *_):
        self.draw()

    def tap(self, sent, *_):
        self.taps.append(sent)
        if sent == "↻ Refresh":
            self.draw()
        else:
            self.asked.append((0, "editmessagetext", {"text": "✓ 1 file is on studio in …"}))


@pytest.mark.parametrize("after, links", [(0, 0), (1, 0), (2, 3), (99, 0)])
def test_the_file_row_presses_refresh_once_the_link_stands(after, links, monkeypatch, tmp_path):
    """`links`: how often the list is read until the link stands. Before that Refresh is not pressed."""
    told, looks = Chat(after), []

    async def until(what, probe, seconds=60, pause=2):
        for _ in range(20):
            if found := await probe():
                return found
        raise AssertionError(what)

    async def rows(world):
        assert not told.taps
        looks.append(1)
        return [{"name": "studio", "online": len(looks) > links}]

    monkeypatch.setattr(join, "until", until)
    monkeypatch.setattr(join, "rows", rows)
    stand = SimpleNamespace(telegram=told, who={"owner": 1, "pc": "benchbox"})
    world = SimpleNamespace(cache={"joined": True}, out=tmp_path, s=stand)
    if after == 99:
        with pytest.raises(AssertionError, match="the button to save on studio"):
            asyncio.run(join.file_to_second(world))
        return
    asyncio.run(join.file_to_second(world))
    assert told.taps == ["↻ Refresh"] * after + ["Save on studio"] and len(looks) == (links + 1 if after else 0)


def test_the_second_machine_is_not_taken_for_the_first(monkeypatch, tmp_path):
    """Both may come from one image; the bot's list tells PCs apart by /etc/machine-id."""
    bench, told = importlib.import_module("vpc.tests.machines.bench"), []

    class Part:
        forwards: dict = {}

        def __init__(self, column=None, *_, **__):
            self.column = column

        async def __aenter__(self):
            return self

        async def run(self, command, *_, **__):
            told.append((self.column, command))
            return 0, "", ""

        async def take(self, number):
            return [None] * number

    async def none(*_, **__):
        return None
    monkeypatch.setattr(bench.standin, "Standins", Part)
    monkeypatch.setattr(bench, "Machine", Part)
    monkeypatch.setattr(bench.places, "Places", Part)
    monkeypatch.setattr(bench.tree, "snapshot", none)
    monkeypatch.setattr(bench, "settle", none)
    monkeypatch.setattr(bench, "phone", none)
    one = bench.Bench("26.04-wayland", tmp_path, False)
    asyncio.run(one._make("two"))
    assert [command for column, command in told if "machine-id-setup" in command] and told[-1][0] == bench.SECOND


def test_a_case_that_wants_a_pc_of_its_own_gets_one(monkeypatch, tmp_path):
    """The parts of the setup share one machine; `setup.deb` after them found it set up and could not be asked."""
    bench, made = importlib.import_module("vpc.tests.machines.bench"), []

    async def make(self, needs):
        made.append(needs)
        self.needs, self.m = needs, object()

    async def drop(self):
        self.m = None
    monkeypatch.setattr(bench.Bench, "_make", make)
    monkeypatch.setattr(bench.Bench, "drop", drop)
    one = bench.Bench("22.04-x11", tmp_path)
    case = importlib.import_module("vpc.tests.machines.case").Case
    part, own = case(None, None, needs="deb"), case(None, None, needs="deb", breaks=True)
    for case in (part, part, own):
        asyncio.run(one.world(case, tmp_path))
    assert made == ["deb", "deb"]


def test_the_slow_line_is_laid_on_the_card_of_a_machine_without_a_default_route(tmp_path):
    fake = tmp_path / "ip"
    fake.write_text("#!/bin/sh\n[ \"$1 $2 $3 $4\" = \"-o route get 10.0.2.2\" ] &&\n"
                    "    echo '10.0.2.2 dev ens3 src 10.0.2.15 uid 0 \\    cache'\nexit 0\n")
    fake.chmod(0o755)
    for command, expected in ((join.SLOW, "tc qdisc add dev ens3 root netem delay 300ms rate 2mbit"),
                              (join.FAST, "tc qdisc del dev ens3 root")):
        said = subprocess.run(["sh", "-c", f"echo {command}"], env={"PATH": f"{tmp_path}:/usr/bin:/bin"},
                              capture_output=True, text=True, timeout=30)
        assert said.stdout.strip() == expected
