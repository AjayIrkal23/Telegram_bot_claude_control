"""net.device.set: a port for a cable."""

import pytest

from vpc.root.verbs import nm
from vpc.tests.data.root_verbs.network import (
    ALONE,
    BOTH,
    CABLE,
    GIRNI,
    WIRED,
    made,  # noqa: F401
    note,
    ports,
    profiles,
    routes,
    writes,
)
from vpc.tests.fixtures.rootlab import PIN, browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import DEVICE, POINT, states


@scenario
async def test_the_port_that_carries_the_link(lab):
    async with lab(shared=True, answers=WIRED) as it:
        phone, args = await it.ready(), {"iface": "enp12s0", "up": False}
        await refused(phone.act("net.device.set", args), "need_pin")
        change = (await phone.act("net.device.set", args, seal=phone.seal(pin=PIN)))["change"]
        await made(it)
        assert change["kind"] == "rev"
        assert writes(it) == [["nmcli", "-w", "30", "device", "disconnect", "enp12s0"]]
        assert note(it)["undo"]["run"] == [nm.back("port", "enp12s0", CABLE)]


@scenario
async def test_a_port_that_carries_nothing(lab):
    answers = [profiles(cable="enp12s0"), ports(cable=f"connected:{CABLE}"), *routes("wlp13s0")]
    async with lab(answers=answers) as it:
        assert await it.verb("net.device.set", {"iface": "enp12s0", "up": False}) is None
        assert writes(it) == [["nmcli", "-w", "30", "device", "disconnect", "enp12s0"]]


@pytest.mark.parametrize("out", [("br0",), ("br0", "wlp13s0"), ("bond0.7",), ()])
@scenario
async def test_a_port_below_a_bridge_or_a_bond_goes_back(lab, out):
    """The way out is then the bridge, and nmcli does not say on which port it rides. When in doubt it is this one."""
    there = ports(cable=f"connected:{CABLE}")
    there["out"] += "br0:bridge:connected:11111111-1111-4111-8111-111111111111\n"
    async with lab(answers=[DEVICE, POINT, profiles(cable="enp12s0"), there, *routes(*out)]) as it:
        answer = await it.verb("net.device.set", {"iface": "enp12s0", "up": False})
        assert answer and answer["change"]["kind"] == "rev"
        await made(it)
        assert note(it)["undo"]["run"] == [nm.back("port", "enp12s0", CABLE)]


@scenario
async def test_a_port_that_is_switched_on_may_take_the_link_over(lab):
    async with lab(answers=[ports(cable="disconnected:"), *ALONE]) as it:
        assert (await it.verb("net.device.set", {"iface": "enp12s0", "up": True}))["change"]["kind"] == "rev"
        await made(it)
        assert writes(it) == [["nmcli", "-w", "30", "device", "connect", "enp12s0"]]
        assert note(it)["undo"]["run"] == [nm.back("port", "enp12s0", "-")]


@scenario
async def test_only_a_port_that_may_be_new_leaves_no_profile_behind(lab):
    """`device connect` makes a profile where none fits. It would join by itself at the next start, so the way back
    takes it away (flag 2 of the checkpoint)."""
    async with lab(answers=[ports(cable="disconnected:"), *ALONE]) as it:
        await it.verb("net.device.set", {"iface": "enp12s0", "up": True})
        await made(it)
        assert next(argv for argv in it.argvs() if "CheckpointCreate" in argv)[-1] == "2"
    async with lab(answers=BOTH) as it:
        await it.verb("net.device.set", {"iface": "enp12s0", "up": False})
        await made(it)
        assert next(argv for argv in it.argvs() if "CheckpointCreate" in argv)[-1] == "0"


@pytest.mark.parametrize(
    "iface, up",
    [
        ("veth0921775", True),  # the inner end of a container: nmcli calls it ethernet
        ("veth0921775", False),
        ("enx0200000000aa", False),  # off already
        ("eno1", True),  # no cable
        ("eno1", False),
        ("br-6c575c22c8a4", False),  # Docker's bridge
    ],
)
@scenario
async def test_the_ports_of_girni_that_stay_as_they_are(lab, iface, up):
    async with lab(shared=True, answers=GIRNI) as it:
        await refused(it.verb("net.device.set", {"iface": iface, "up": up}), "refused")
        assert writes(it) == [] and it.core.changes.all() == []


@scenario
async def test_a_port_that_another_program_holds_is_left_to_it(lab):
    """The app shows no button for it (`readonly`), and the verb must not be the back door."""
    held = "connected (externally):e6029b8d-591c-4410-a55e-dd8ce85e2c5c"
    async with lab(answers=[ports(cable=held), *ALONE]) as it:
        error = await refused(it.verb("net.device.set", {"iface": "enp12s0", "up": False}), "refused")
        assert "NetworkManager" in error.msg and writes(it) == []


@scenario
async def test_the_cable_of_girni_goes_back(lab):
    """Its own address is fixed and it is the only way in: off only with the PIN, and back without Keep."""
    async with lab(shared=True, answers=GIRNI) as it:
        phone = await it.ready()
        await phone.act("net.device.set", {"iface": "eth0", "up": False}, seal=phone.seal(pin=PIN))
        await made(it)
        it.pass_time(61)
        await it.settle(lambda: states(it)[-1] == "reverted")
        assert nm.back("port", "eth0", CABLE) in it.argvs()


@pytest.mark.parametrize(
    "iface, up, code",
    [
        ("wlp13s0", False, "refused"),  # Wi-Fi off, by another door
        ("docker0", False, "refused"),
        ("lo", False, "refused"),
        ("eth9", True, "not_found"),
        ("--help", True, "not_found"),
        ("enp12s0", True, "refused"),  # no cable in it
        ("enp12s0", False, "refused"),  # off already
    ],
)
@scenario
async def test_ports_that_cannot_be_switched(lab, iface, up, code):
    async with lab(answers=ALONE) as it:
        await refused(it.verb("net.device.set", {"iface": iface, "up": up}), code)
        assert writes(it) == []
