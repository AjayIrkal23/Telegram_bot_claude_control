"""What nmcli says when it fails, as he reads it; and a change that begins while another verb is still looking."""

import asyncio

import pytest

from vpc.common.protocol import VpcError
from vpc.root.verbs import nmcli
from vpc.tests.data.root_verbs.network import (
    ALONE,
    BOTH,
    CABLE,
    CAFE,
    HOME,
    OVPN,
    SPOT,
    WG,
    ports,
    profiles,
    routes,
    shown,
    writes,
)
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import states

# nmcli 1.36.6 and 1.54 put the hint behind every activation that failed (connections.c, active_connection_hint), and
# the warning before everything while an update waits for NetworkManager's restart
HINT = f"Hint: use 'journalctl -xe NM_CONNECTION={CAFE} + NM_DEVICE=wlp13s0' to get more details.\n"
WARNING = (
    "Warning: nmcli (1.36.6) and NetworkManager (1.36.4) versions don't match. Restarting NetworkManager is advised.\n"
)
FAILED = "Error: Connection activation failed: "


@pytest.mark.parametrize(
    "err, parts",
    [
        (f"{FAILED}IP configuration could not be reserved\n{HINT}", ["IP configuration could not be reserved"]),
        (f"{WARNING}{FAILED}The connection attempt timed out\n{HINT}", ["The connection attempt timed out"]),
        # a wrong password is what he meets most, and nmcli has no word for it
        (f"{FAILED}Secrets were required, but not provided\n{HINT}", ["Secrets were required", "password is wrong"]),
        (f"{FAILED}Invalid secrets\n{HINT}", ["password is wrong"]),
        ("", ["nmcli ended with 4"]),
    ],
)
@pytest.mark.parametrize("act, uuid", [("net.wifi.connect", CAFE), ("net.vpn.up", WG)])
@scenario
async def test_he_reads_why_and_not_the_hint_for_a_terminal(lab, act, uuid, err, parts):
    fails = {"argv": ["nmcli", "-w", "30", "connection", "up"], "rc": 4, "err": err}
    async with lab(answers=[fails, *ALONE]) as it:
        await it.verb(act, {"uuid": uuid})
        await it.settle(lambda: states(it)[-1:] == ["failed"])
        said = it.events[-1]["msg"]
        assert all(part in said for part in parts)
        assert not any(word in said for word in ("journalctl", "Warning", "Error:"))


@pytest.mark.parametrize(
    "act, args, command",
    [
        ("net.metered", {"uuid": HOME, "value": "yes"}, ["nmcli", "connection", "modify"]),
        ("net.autoconnect", {"uuid": HOME, "on": False, "priority": 0}, ["nmcli", "connection", "modify"]),
        ("net.wifi.forget", {"uuid": CAFE}, ["nmcli", "connection", "delete"]),
        ("net.wifi.radio", {"on": True}, ["nmcli", "radio"]),
    ],
)
@scenario
async def test_the_same_for_what_answers_at_once(lab, act, args, command):
    async with lab(answers=[{"argv": command, "rc": 1, "err": f"{WARNING}Error: not authorized\n"}, *ALONE]) as it:
        assert (await refused(it.verb(act, args), "failed")).msg == "not authorized"


# saving a profile saves all of it, also what another change only tries: an address without Keep would stay on the disk

_SPOT = f"{SPOT}:802-11-wireless:yes:wlp13s0:no:vpc-hotspot\n"
RUNS = [
    shown(HOME, **{"802_11_wireless__mode": "infrastructure"}),
    shown(CAFE, **{"802_11_wireless__mode": "infrastructure"}),
    shown(SPOT, **{"802_11_wireless__mode": "ap"}),
    profiles(home="", cable="enp12s0", more=_SPOT),
    ports(cable=f"connected:{CABLE}"),
    *routes("wlp13s0"),
]


@pytest.mark.parametrize(
    "act, args",
    [
        ("net.metered", {"uuid": CABLE, "value": "yes"}),
        ("net.autoconnect", {"uuid": CABLE, "on": False, "priority": 0}),
        ("net.wifi.forget", {"uuid": CAFE}),
        ("net.vpn.delete", {"uuid": OVPN}),
        ("net.hotspot.stop", {}),
        ("net.device.set", {"iface": "enp12s0", "up": False}),
    ],
)
@scenario
async def test_a_change_that_begins_while_we_are_still_looking(lab, act, args):
    """NetworkManager can take seconds to answer, and in that time his other device changes the address."""
    async with lab(answers=RUNS) as it:
        real, slow = it.core.run, nmcli.PORTS if act == "net.device.set" else nmcli.PROFILES

        async def nothing() -> None:
            pass

        async def run(argv, *more, **named):
            answer = await real(argv, *more, **named)
            if argv == slow and not it.core.changes.all():
                await it.core.changes.start("rev", "Address of Home", 60, apply=nothing)
            return answer

        it.core.run = run
        await refused(it.verb(act, args), "busy")
        assert writes(it) == []


@scenario
async def test_while_vpc_root_starts_nobody_is_told_to_press_keep(lab):
    async with lab(answers=BOTH) as it:
        it.core.changes.ready = False
        error = await refused(it.verb("net.metered", {"uuid": CAFE, "value": "yes"}), "busy")
        assert "being taken back" in error.msg and "Keep" not in error.msg


# a PC without NetworkManager (contracts 29)

GONE = {"argv": nmcli.RUNNING, "rc": 8, "err": "Error: NetworkManager is not running.\n"}
SENTENCE = "manages its network with systemd-networkd; that is changed at the PC."


@pytest.mark.parametrize(
    "act, args",
    [
        ("net.wifi.radio", {"on": False}),
        ("net.wifi.scan", {}),
        ("net.metered", {"uuid": HOME, "value": "yes"}),
        ("net.vpn.up", {"uuid": WG}),
        ("net.device.set", {"iface": "enp12s0", "up": False}),
        ("net.hotspot.stop", {}),
    ],
)
@scenario
async def test_without_networkmanager_what_goes_through_nmcli_is_not_supported(lab, act, args):
    async with lab(answers=[GONE, *ALONE]) as it:
        error = await refused(it.verb(act, args), "not_supported")
        assert error.msg.endswith(SENTENCE) and it.argvs() == [nmcli.RUNNING]


@scenario
async def test_the_ports_are_listed_without_asking_for_networkmanager(lab):
    async with lab(answers=[GONE, *ALONE]) as it:
        await it.verb("net.ports", {})
        assert nmcli.RUNNING not in it.argvs()


def test_a_pc_without_the_program_answers_the_same():
    """vpc-root cannot start what is not there: the runner says `not_supported` of the program, not the sentence."""

    class Rctx:
        config = type("Config", (), {"pc": "benchbox"})

        async def run(self, argv, timeout=60):
            raise VpcError("not_supported", "nmcli is not installed on this PC.")

    async def verb(rctx, args, secret):
        raise AssertionError("it ran")

    wrapped = nmcli.only_with_nm({"net.metered": verb, "net.hosts.set": verb, "net.firewall.enable": verb})
    assert wrapped["net.hosts.set"] is verb and wrapped["net.firewall.enable"] is verb
    with pytest.raises(VpcError) as found:
        asyncio.run(wrapped["net.metered"](Rctx(), {}, {}))
    assert (found.value.code, found.value.msg) == ("not_supported", f"benchbox {SENTENCE}")
