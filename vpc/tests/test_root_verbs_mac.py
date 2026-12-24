"""net.mac.set, .autoconnect, .metered."""

import pytest

from vpc.root.verbs import nm
from vpc.tests.data.root_verbs.network import (
    ALONE,
    BOTH,
    CABLE,
    CAFE,
    HOME,
    made,  # noqa: F401
    note,
    ports,
    profiles,
    shown,
    writes,
)
from vpc.tests.fixtures.rootlab import PIN, browser, lab, refused, scenario, telegram  # noqa: F401


def modify(uuid, *pairs, temporary=True) -> list[str]:
    return ["nmcli", "connection", "modify", *(["--temporary"] if temporary else []), "uuid", uuid, *pairs]


async def kept(it, phone, change) -> None:
    await phone.auth()
    await phone.act("change.keep_root", {"id": change["id"]})


@pytest.mark.parametrize(
    "uuid, name, value, answers",
    [
        (HOME, "802-11-wireless.cloned-mac-address", "stable", ALONE),
        (CABLE, "802-3-ethernet.cloned-mac-address", "02:1a:2b:3c:4d:5e", BOTH),
    ],
)
@scenario
async def test_mac(lab, uuid, name, value, answers):
    old = {"argv": ["nmcli", "-t", "-f", name], "out": f"{name}:04:42:1A:1B:A6:0C\n"}
    async with lab(answers=[old, *answers]) as it:
        await it.verb("net.mac.set", {"uuid": uuid, "mac": value})
        await made(it)
        up = ["nmcli", "-w", "25", "connection", "up", "uuid", uuid]
        assert writes(it) == [modify(uuid, name, value.upper() if ":" in value else value), up]
        assert note(it)["undo"]["run"] == [modify(uuid, name, "04:42:1A:1B:A6:0C"), up]


@pytest.mark.parametrize(
    "mac",
    ["", "stolen", "01:00:5e:00:00:01", "ff:ff:ff:ff:ff:ff", "00:00:00:00:00:00", "02:1a:2b:3c:4d", "021a2b3c4d5e"],
)
@scenario
async def test_what_is_no_hardware_address(lab, mac):
    async with lab(answers=ALONE) as it:
        await refused(it.verb("net.mac.set", {"uuid": HOME, "mac": mac}), "bad_args")
        assert writes(it) == []


# what needs no way back


@scenario
async def test_autoconnect_and_metered(lab):
    async with lab(answers=ALONE) as it:
        assert await it.verb("net.autoconnect", {"uuid": CAFE, "on": False, "priority": -5}) is None
        assert await it.verb("net.metered", {"uuid": CAFE, "value": "unknown"}) is None
        pairs = ["connection.autoconnect", "no", "connection.autoconnect-priority", "-5"]
        assert writes(it) == [
            modify(CAFE, *pairs, temporary=False),
            modify(CAFE, "connection.metered", "unknown", temporary=False),
        ]


@scenario
async def test_not_before_an_earlier_change_has_been_taken_back(lab):
    """vpc-root has just started: saving a profile now would save what the way back is about to undo."""
    async with lab(answers=ALONE) as it:
        it.core.changes.ready = False
        await refused(it.verb("net.metered", {"uuid": CAFE, "value": "yes"}), "busy")
        assert writes(it) == []


@scenario
async def test_a_cable_that_joins_at_once_has_a_way_back(lab):
    """The plug is in and its connection waits: with autoconnect on, NetworkManager takes it now, before Wi-Fi."""
    old = shown(CABLE, connection__autoconnect="no", **{"connection__autoconnect_priority": "0"})
    async with lab(answers=[old, profiles(), ports(cable="disconnected:"), *ALONE]) as it:
        phone = await it.ready()
        change = (await phone.act("net.autoconnect", {"uuid": CABLE, "on": True, "priority": 1}))["change"]
        await made(it)
        pairs = ["connection.autoconnect", "yes", "connection.autoconnect-priority", "1"]
        assert writes(it) == [modify(CABLE, *pairs)]
        before = ["connection.autoconnect", "no", "connection.autoconnect-priority", "0"]
        assert note(it)["undo"]["run"] == [modify(CABLE, *before), nm.back("port", "enp12s0", "-")]
        await kept(it, phone, change)
        assert writes(it)[-1] == modify(CABLE, *pairs, temporary=False)
