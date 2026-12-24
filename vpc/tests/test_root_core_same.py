"""Which newer change is about the same thing as a way back that has failed, and so drops it (contracts 7)."""

import re
from pathlib import Path

import pytest

from vpc.root import undo
from vpc.root.verbs import nm, putback
from vpc.tests.fixtures.rootback import OLD_A, OLD_B, RELOAD, A, B, C, change, failed, notes, start_again
from vpc.tests.fixtures.rootlab import browser, lab, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import record


@pytest.fixture(autouse=True)
def at_once(monkeypatch):
    monkeypatch.setattr(undo, "PAUSE", 0)


@scenario
async def test_a_newer_change_of_one_connection_drops_only_its_steps(lab):
    async with lab() as it:
        phone = await it.ready()
        await failed(it, phone, {"run": [OLD_A, OLD_B]}, [OLD_A, OLD_B])
        await change(it, phone, {"run": [nm.back("again", "wlan0", A)]}, keep=True)
        assert notes(it) == [{"files": {}, "run": [OLD_B]}]
        assert await start_again(it) == [OLD_B]


@pytest.mark.parametrize(
    "old, newer, devices, stays",
    [
        (RELOAD, ["ufw", "--force", "disable"], (), False),
        (RELOAD, OLD_A, (), True),
        (OLD_A, nm.back("again", "eth0", B), ("eth0",), True),
        (nm.back("port", "wlan0", A), nm.back("port", "wlan0", B), (), False),  # another network on the same port
        (nm.back("port", "wlan0", "-"), OLD_B, ("wlan0",), False),
        (nm.back("port", "wlan0", A), nm.back("port", "eth0", B), ("eth0",), True),
        (nm.back("radio", A), nm.back("port", "wlan0", B), ("wlan0",), False),  # it would open A over the newer one
        (nm.back("port", "wlan0", A), nm.back("radio", "-"), (), False),
        (nm.back("radio", "-"), OLD_A, (), True),
        (["nmcli", "-w", "25", "connection", "up", "uuid", A], nm.back("port", "wlan0", B), ("wlan0",), False),
        (nm.back("vpn", A, "up"), nm.back("vpn", B, "down"), (), False),  # each takes the whole way out
        (nm.back("vpn", A, "up"), ["warp-cli", "--accept-tos", "connect"], (), False),
        (nm.back("gone", C), nm.back("port", "wlan0", B), ("wlan0",), True),  # a profile that was only tried
        (nm.back("gone", C), nm.back("vpn", C, "up"), (), False),
        (["rfkill", "unblock", "bluetooth"], nm.back("radio", A), (), True),
    ],
)
@scenario
async def test_which_newer_change_is_about_the_same_thing(lab, old, newer, devices, stays):
    async with lab() as it:
        phone = await it.ready()
        await failed(it, phone, {"run": [old]}, [old])
        await change(it, phone, {"run": [newer]}, devices, keep=True)
        assert notes(it) == ([{"files": {}, "run": [old]}] if stays else [])


@scenario
async def test_a_change_without_keep_counts_too(lab):
    """What cannot cut the link is made at once, as the priority of a connection."""
    async with lab() as it:
        phone = await it.ready()
        await failed(it, phone, {"run": [OLD_A, OLD_B]}, [OLD_A, OLD_B])
        record(it, "net.autoconnect")
        await phone.act("net.autoconnect", {"uuid": A, "on": True, "priority": 5})
        assert notes(it) == [{"files": {}, "run": [OLD_B]}]


@scenario
async def test_a_change_that_was_never_made_drops_nothing(lab):
    async with lab() as it:
        phone = await it.ready()
        await failed(it, phone, {"run": [OLD_A]}, [OLD_A])
        it.answer([{"argv": ["systemd-run"], "rc": 1, "err": "no bus"}])
        await change(it, phone, {"run": [OLD_A]}, wait="failed")
        assert notes(it) == [{"files": {}, "run": [OLD_A]}]


def test_the_firewall_is_one_thing_with_its_files():
    assert undo.about(RELOAD) & undo.about_file("/etc/ufw/user.rules")
    assert not undo.about(RELOAD) & undo.about_file("/etc/hosts")


def test_every_word_of_putback_is_understood():
    """A new one would count as the program python3, and nothing newer would ever drop it."""
    table = re.search(r'\{"port": port.*?\}', Path(putback.__file__).read_text())[0]
    words = re.findall(r'"(\w+)":', table)
    assert set(words) >= {"port", "again", "radio", "vpn", "gone"}
    for word in words:
        assert A in undo.about(nm.back(word, *(["wlan0"] if word in ("port", "again") else []), A))
