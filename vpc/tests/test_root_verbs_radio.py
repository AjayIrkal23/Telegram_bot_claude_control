"""net.wifi.radio, .off_for, net.airplane_for and net.device.set: what can switch the only link off."""

import pytest

from vpc.root.verbs import nm
from vpc.tests.data.root_verbs.network import (
    ALONE,
    BOTH,
    CABLE,
    HOME,
    blocked,
    made,  # noqa: F401
    note,
    ports,
    profiles,
    radio,
    routes,
    writes,
)
from vpc.tests.fixtures.rootlab import PIN, browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import DEVICE, POINT, states

OFF = ["nmcli", "radio", "wifi", "off"]


@scenario
async def test_radio_off_is_refused_while_it_is_the_only_link(lab):
    async with lab(answers=ALONE) as it:
        error = await refused(it.verb("net.wifi.radio", {"on": False}), "refused")
        assert "Off for a while" in error.msg and writes(it) == []


@pytest.mark.parametrize(
    "answers",
    [
        [profiles(), ports(), radio()],  # nobody says which way out leads
        [profiles(), ports(cable=f"connected:{CABLE}"), *routes("wlp13s0"), radio()],  # a cable that leads nowhere
        [profiles(), ports(), *routes("docker0", "tun0", "CloudflareWARP", "wlp13s0"), radio()],  # they ride on Wi-Fi
        [profiles(), ports(cable="disconnected:"), *routes("enp12s0", "wlp13s0"), radio()],
    ],
)
@scenario
async def test_what_does_not_count_as_another_link(lab, answers):
    async with lab(answers=answers) as it:
        await refused(it.verb("net.wifi.radio", {"on": False}), "refused")
        assert writes(it) == []


@scenario
async def test_radio_off_beside_a_cable(lab):
    async with lab(answers=BOTH) as it:
        change = (await it.verb("net.wifi.radio", {"on": False}))["change"]
        await made(it)
        assert change["kind"] == "rev" and writes(it) == [OFF]
        assert note(it)["undo"]["run"] == [nm.back("radio", HOME)]


@scenario
async def test_radio_on_needs_no_way_back(lab):
    async with lab(answers=ALONE) as it:
        assert await it.verb("net.wifi.radio", {"on": True}) is None
        assert writes(it) == [["nmcli", "radio", "wifi", "on"]]


@pytest.mark.parametrize("hardware, code", [("disabled", "failed"), ("enabled", None), ("missing", None)])
@scenario
async def test_a_switch_on_the_pc_itself_that_keeps_wifi_off(lab, hardware, code):
    """NetworkManager takes "on" and ends with 0, and the app would say "Wi-Fi is on."."""
    state = {"argv": ["nmcli", "-t", "-f", "WIFI-HW", "radio"], "out": f"{hardware}\n"}
    async with lab(answers=[state, *ALONE]) as it:
        work = it.verb("net.wifi.radio", {"on": True})
        assert "itself" in (await refused(work, code)).msg if code else await work is None


@pytest.mark.parametrize("minutes", [1, 5, 15])
@scenario
async def test_off_for_a_while(lab, minutes):
    """The one way to switch mercy's only link off: the timer that brings it back runs before it goes."""
    async with lab(answers=ALONE) as it:
        change = (await it.verb("net.wifi.off_for", {"minutes": minutes}))["change"]
        assert change["kind"] == "timed" and change["seconds"] == minutes * 60 and "keep_act" not in change
        await made(it)
        timer = next(argv for argv in it.argvs() if argv[0] == "systemd-run")
        assert f"--on-active={minutes * 60}" in timer and it.argvs().index(timer) < it.argvs().index(OFF)
        assert note(it)["undo"]["run"] == [nm.back("radio", HOME)]
        it.pass_time(minutes * 60 + 1)
        await it.settle(lambda: states(it)[-1] == "reverted")
        assert it.argvs().count(nm.back("radio", HOME)) == 1


@scenario
async def test_flight_mode(lab):
    async with lab(answers=ALONE) as it:
        await it.verb("net.airplane_for", {"minutes": 5})
        await made(it)
        assert writes(it) == [["rfkill", "block", "bluetooth"], OFF]
        assert note(it)["undo"]["run"] == [nm.back("radio", HOME), ["rfkill", "unblock", "bluetooth"]]


@scenario
async def test_flight_mode_leaves_bluetooth_off_that_was_off(lab):
    async with lab(answers=[blocked("blocked"), *ALONE]) as it:
        await it.verb("net.airplane_for", {"minutes": 5})
        await made(it)
        assert writes(it) == [OFF] and note(it)["undo"]["run"] == [nm.back("radio", HOME)]


@scenario
async def test_a_search_that_is_running_already_is_no_failure(lab):
    said = "Error: Scanning not allowed while already scanning.\n"
    rescan = ["nmcli", "device", "wifi", "rescan", "ifname", "wlp13s0"]
    async with lab(answers=[{"argv": rescan, "rc": 1, "err": said}, *ALONE]) as it:
        assert await it.verb("net.wifi.scan") is None


@scenario
async def test_forgetting_what_runs_on_a_second_card_guards_that_card(lab):
    """A USB stick beside the built-in card: the way back has to bring the network up where it ran."""
    there = ports(wifi="disconnected:")
    there["out"] += f"wlx0200000000bb:wifi:connected:{HOME}\n"
    async with lab(answers=[profiles(home="wlx0200000000bb"), there, DEVICE, POINT, *routes("wlx0200000000bb")]) as it:
        await it.verb("net.wifi.forget", {"uuid": HOME})
        await made(it)
        assert DEVICE["argv"] + ["s", "wlx0200000000bb"] in it.argvs()
        assert note(it)["undo"]["run"] == [nm.back("port", "wlx0200000000bb", HOME)]


@scenario
async def test_wifi_that_is_off_already(lab):
    """Its way back would switch it on."""
    async with lab(answers=[radio(False), *BOTH]) as it:
        for act, args in (
            ("net.wifi.radio", {"on": False}),
            ("net.wifi.off_for", {"minutes": 1}),
            ("net.airplane_for", {"minutes": 1}),
        ):
            await refused(it.verb(act, args), "refused")
        assert writes(it) == []
