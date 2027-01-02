"""The cases of the setup, the joined PCs, the disasters and the commands, without a machine: none may pass on a PC that
answers nothing (a case that does is worse than none), and his test phone opens what vpc-root seals to it."""
import asyncio
import importlib
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from vpc.common.protocol import b64u
from vpc.root.auth.keys import RootKey
from vpc.tests.machines import case, flows, image, oldpc, tree
from vpc.tests.machines import device as phones

AREAS = ("setup", "setup_parts", "setup_changes", "commands", "join", "join_bots", "bot", "disasters", "disasters_away",
         "disasters_setup", "disasters_more", "disasters_killed", "disasters_line", "disasters_clock", "setup_text")
CASES = {row: one for area in AREAS
         for row, one in importlib.import_module(f"vpc.tests.machines.cases.{area}").CASES.items()}


class Silent:
    """A machine, a phone or a stand-in that does what it is told and answers nothing."""

    def __init__(self, **more):
        self.__dict__.update(more)

    def __getattr__(self, name):
        async def nothing(*_, **__):
            return {}
        return nothing

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None


class Machine(Silent):
    column, data = "22.04-x11", {"ubuntu": "22.04", "desktop": True}

    async def run(self, *_, **__):
        return 0, "", ""


class Phone(Silent):
    def __init__(self, *_, **__):
        super().__init__(seen=[], epoch=None, ws=None, seal=lambda **_: {}, _data=lambda answer: None)


class Telegram:
    def __init__(self):
        self.asked, self.sent, self.answered, self.started = [], [], [], set()

    def say(self, *_, **__):
        return 1

    tap = say

    def quiet(self, on):
        pass

    def revoke(self, token):
        pass


def world(folder: Path) -> case.World:
    who = {"token": "1000001:made-up", "owner": 4711, "pc": "benchbox", "pin": "482913", "join": "made-up",
           "host": "pc-made-up.machines.internal"}
    stand = SimpleNamespace(who=who, line="vpc1.made-up", out=folder, telegram=Telegram(), front=Silent(),
                            files=SimpleNamespace(more=[]), prepare=Silent().prepare)
    return case.World(Machine(), stand, Phone(), folder, Machine(), None)


@pytest.fixture
def nothing_there(tmp_path, monkeypatch):
    made = tmp_path / "made"
    made.write_text("made up")
    monkeypatch.setattr(case, "PATIENCE", 0)
    monkeypatch.setattr(flows, "release", lambda: tmp_path)
    monkeypatch.setattr(flows, "newer", lambda *a, **k: made)
    monkeypatch.setattr(oldpc, "old_bot", lambda who: tmp_path)          # made up: git is not asked
    monkeypatch.setattr(flows, "scratch", lambda: tmp_path)
    monkeypatch.setattr(tree, "built_deb", lambda folder: made)
    monkeypatch.setattr(tree, "wheels", lambda *a: tmp_path)
    monkeypatch.setattr(image, "password", lambda *a: "made-up")
    monkeypatch.setattr(phones, "Device", Phone)
    return world(tmp_path)


@pytest.mark.parametrize("row", sorted(CASES))
def test_no_case_passes_on_a_pc_that_answers_nothing(row, nothing_there):
    one = CASES[row]

    async def play():
        await one.proof(nothing_there, await one.do(nothing_there))
    with pytest.raises(AssertionError):
        asyncio.run(play())


@pytest.mark.parametrize("column, said, passes", [
    ("22.04-x11", "@as []\nabsent\n", True),
    ("22.04-x11", "['ubuntu-dock@ubuntu.com']\nabsent\n", True),
    ("22.04-x11", "['virtual-pc@docketrun']\nthere\n", False),       # the step of Wayland ran on X11
    ("22.04-x11", "@as []\nthere\n", False),
    ("26.04-wayland", "['virtual-pc@docketrun']\nthere\n", True),
    ("26.04-wayland", "@as []\nabsent\n", False),
])
def test_the_extension_is_on_wayland_alone(column, said, passes, nothing_there):
    there = nothing_there
    there.cache["before"] = {}                                      # the setup itself is not run again

    async def answer(*_, **__):
        return 0, said, ""
    there.m.column, there.m.run = column, answer
    proof = CASES["install.desktop"].proof
    if passes:
        asyncio.run(proof(there, {}))
    else:
        with pytest.raises(AssertionError):
            asyncio.run(proof(there, {}))


@pytest.mark.parametrize("row, said", [
    ("disaster.suspend", "PM: suspend entry (deep)\nlinks to the server: 1\n"),
    ("disaster.firewall", "Status: active\n"),
])
def test_a_proof_that_passes_leaves_evidence(row, said, nothing_there):
    """The runner counts a case that writes nothing as failed."""
    there = nothing_there

    async def answer(*_, **__):
        return 0, said, ""

    async def topic(*_, **__):
        return {"rows": []}
    there.m.run, there.d.topic = answer, topic
    asyncio.run(CASES[row].proof(there, None))
    assert [one.name for one in there.out.iterdir() if one.name != "made"]


@pytest.mark.parametrize("row, slow, said", [
    ("disaster.disk_full", "/dev/zero", " 0\n"),                    # filling the disk
    ("disaster.firewall", "ufw status", "Status: active\nStatus: inactive\n"),    # waiting until it is off again
])
def test_the_phone_is_connected_anew_after_a_long_wait(row, slow, said, nothing_there):
    """The PC cuts a phone that nobody reads for half a minute."""
    there, gone = nothing_there, []

    async def run(command, *_, **__):
        if slow in command:
            gone.append("cut")
        return 0, said, ""

    async def enter():
        gone.clear()

    async def act(*_, **__):
        assert not gone, "the phone was cut while the case waited"
        return {"change": {"id": 1}}
    there.m.run, there.d.__aenter__, there.d.act = run, enter, act
    asyncio.run(CASES[row].do(there))


def test_a_pin_that_a_removal_left_is_not_given_again(nothing_there, monkeypatch):
    """The setup refuses an answer for a PIN that the PC has (adding-a-pc.md 3)."""
    cases, pins = importlib.import_module("vpc.tests.machines.cases.disasters_setup"), []

    async def setup(world, *words, given=None):
        if not words:
            pins.append("pin" in given)

    async def said(*_, **__):
        return "not-there"

    async def as_before(*_, **__):
        return {"files": set(), "units": set(), "packages": set()}
    monkeypatch.setattr(cases, "setup", setup)
    monkeypatch.setattr(cases, "sh", said)
    monkeypatch.setattr(flows, "opened", as_before)
    monkeypatch.setattr(flows, "state", as_before)
    asyncio.run(CASES["disaster.removal"].do(nothing_there))
    assert pins == [True, False, False]     # the app; the bot alone (no PIN question); the app over the kept PIN


@pytest.mark.parametrize("row", ["join", "setup.change.join"])
def test_the_phone_is_connected_anew_after_the_second_pc_was_set_up(row, nothing_there, monkeypatch):
    """A setup takes minutes, and the first PC cuts a phone that nobody reads meanwhile."""
    there, gone = nothing_there, []

    async def slow(*_, **__):
        gone.append("cut")
        return ""

    async def enter():
        gone.clear()

    async def secret(*_, **__):
        assert not gone, "the phone was cut while the second PC was set up"
        return {"line": "vpc1.made-up"}
    monkeypatch.setattr(importlib.import_module("vpc.tests.machines.cases.join"), "setup", slow)
    there.d.__aenter__, there.d.secret = enter, secret
    asyncio.run(CASES[row].do(there))
    assert not gone, "the proof would ask a phone that the PC has cut"


def test_the_phone_of_the_verify_part_goes_to_the_address_that_the_pc_took(nothing_there, monkeypatch):
    """A setup with the server's line makes a name of its own: the stand-in's `who["host"]` is not it."""
    bench = importlib.import_module("vpc.tests.machines.bench")
    parts, asked = importlib.import_module("vpc.tests.machines.cases.setup_parts"), []

    async def phone(m, s, seconds=120, host=None):
        asked.append(host)
        return Phone()

    async def told(*_, **__):
        return 0, '{"host": "pc-taken.machines.internal"}', ""

    async def fine(*_, **__):
        return {}
    nothing_there.m.run = told
    monkeypatch.setattr(bench, "phone", phone)
    monkeypatch.setattr(parts, "works", fine)
    asyncio.run(CASES["install.verify"].proof(nothing_there, {}))
    assert asked == ["pc-taken.machines.internal"]


def test_a_refused_run_may_keep_the_address_it_proposed_and_nothing_else():
    cases = importlib.import_module("vpc.tests.machines.cases.disasters_setup")
    kept = "+ files: 600 tester:tester f /home/tester/.config/vpc/setup-front.json"
    assert cases.beyond_the_proposal([kept, "+ files: 755 tester:tester d /home/tester/.config/vpc"]) == []
    for other in ("+ files: 644 tester:tester f /home/tester/.config/vpc/setup-front.json",
                  "+ files: 600 root:root f /etc/vpc/setup.json", "- units: cron.service enabled enabled"):
        assert cases.beyond_the_proposal([kept, other]) == [other]


def test_the_phone_opens_an_answer_that_vpc_root_seals(tmp_path):
    key, sid = RootKey(tmp_path / "root.key", "pc.example"), os.urandom(16)
    phone = phones.Device.__new__(phones.Device)
    phone.root_pub, phone.ready, phone.sealed = key.public, {"sid": b64u(sid)}, 0
    phone.pc = SimpleNamespace(host="pc.example")

    async def signed(act, args, **more):
        opened = key.open(more["seal"], sid)                                    # what vpc-root does with it
        assert (act, opened.data["pin"]) == ("vpc.pc.invite", "482913")
        return {"ok": True, "data": {"reply": opened.reply({"line": "vpc1.made-up"})}}
    phone.signed = signed
    got = asyncio.run(phone.secret("vpc.pc.invite", {"bot": True, "login": False}, pin="482913"))
    assert got == {"line": "vpc1.made-up"}
