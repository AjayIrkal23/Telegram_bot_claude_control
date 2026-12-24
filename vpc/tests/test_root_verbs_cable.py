"""net.device.set: a port for a cable."""

import pytest

from vpc.root.verbs import nm
from vpc.tests.data.root_verbs.network import (
    ALONE,
    CABLE,
    WIRED,
    made,  # noqa: F401
    note,
    ports,
    profiles,
    routes,
    writes,
)
from vpc.tests.fixtures.rootlab import PIN, browser, lab, refused, scenario, telegram  # noqa: F401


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


@scenario
async def test_a_port_that_is_switched_on_may_take_the_link_over(lab):
    async with lab(answers=[ports(cable="disconnected:"), *ALONE]) as it:
        assert (await it.verb("net.device.set", {"iface": "enp12s0", "up": True}))["change"]["kind"] == "rev"
        await made(it)
        assert writes(it) == [["nmcli", "-w", "30", "device", "connect", "enp12s0"]]
        assert note(it)["undo"]["run"] == [nm.back("port", "enp12s0", "-")]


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
