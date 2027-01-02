"""net.wifi.* on saved networks, the radio, net.device.set: the way back is there before anything changes, and it works
when Keep never comes, when vpc-root is started again, and when the change itself fails."""

import pytest

from vpc.root.verbs import nm
from vpc.tests.data.root_verbs.network import (
    ALONE,
    BOTH,
    CABLE,
    CAFE,
    HOME,
    NOBODY,
    WG,
    WIRED,
    blocked,
    made,  # noqa: F401
    note,
    shown,
    writes,
)
from vpc.tests.fixtures.rootlab import PIN, browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import DEVICE, states


@scenario
async def test_scan(lab):
    async with lab(answers=ALONE) as it:
        assert await it.verb("net.wifi.scan") is None
        rescan = ["nmcli", "device", "wifi", "rescan", "ifname", "wlp13s0"]
        assert writes(it) == [rescan]
        said = "Error: Scanning not allowed immediately following previous scan.\n"
        it.answer([{"argv": rescan, "rc": 1, "err": said}, *ALONE])
        await it.verb("net.wifi.scan")
        it.answer([{"argv": rescan, "rc": 1, "err": "Error: not authorized\n"}, *ALONE])
        await refused(it.verb("net.wifi.scan"), "failed")


@pytest.mark.parametrize(
    "act, args",
    [
        ("net.wifi.scan", {}),
        ("net.wifi.connect", {"uuid": CAFE}),
        ("net.wifi.join", {"ssid": "SG9tZQ", "hidden": False}),
        ("net.wifi.forget", {"uuid": CAFE}),
        ("net.wifi.radio", {"on": False}),
        ("net.wifi.radio", {"on": True}),
        ("net.wifi.off_for", {"minutes": 1}),
        ("net.airplane_for", {"minutes": 1}),
        ("net.hotspot.start", {"ssid": "x"}),
        ("net.hotspot.stop", {}),
    ],
)
@scenario
async def test_a_pc_without_wifi(lab, act, args):
    async with lab(shared=True, answers=[*WIRED, blocked()]) as it:
        error = await refused(it.verb(act, args, {"password": "12345678"}), "not_supported")
        assert error.msg == "girni has no Wi-Fi." and writes(it) == []


@scenario
async def test_connect_and_keep(lab):
    async with lab(answers=ALONE) as it:
        phone = await it.ready()
        change = (await phone.act("net.wifi.connect", {"uuid": CAFE}))["change"]
        assert change["kind"] == "rev" and change["seconds"] == 60 and writes(it) == []
        await made(it)
        # armed before: the checkpoint on this card, the notes, the timer
        assert DEVICE["argv"] + ["s", "wlp13s0"] in it.argvs()
        order = [argv[0] for argv in it.argvs()] + [""]
        last = [argv for argv in it.argvs() if argv[0] == "nmcli"][-1]
        assert last == ["nmcli", "-w", "30", "connection", "up", "uuid", CAFE, "ifname", "wlp13s0"]
        assert order.index("systemd-run") < it.argvs().index(last) and writes(it) == [last]
        assert note(it)["undo"]["run"] == [nm.back("port", "wlp13s0", HOME)]
        await phone.auth()
        await phone.act("change.keep_root", {"id": change["id"]})
        assert states(it)[-1] == "kept" and nm.back("port", "wlp13s0", HOME) not in it.argvs()


@scenario
async def test_connect_without_keep_goes_back(lab):
    async with lab(answers=ALONE) as it:
        await it.verb("net.wifi.connect", {"uuid": CAFE})
        await made(it)
        it.pass_time(61)
        await it.settle(lambda: states(it)[-1] == "reverted")
        assert nm.back("port", "wlp13s0", HOME) in it.argvs()


@scenario
async def test_connect_goes_back_when_vpc_root_starts_again(lab):
    async with lab(answers=ALONE) as it:
        await it.verb("net.wifi.connect", {"uuid": CAFE})
        await made(it)
        await it.again()
        assert it.argvs().count(nm.back("port", "wlp13s0", HOME)) == 1
        assert not list(it.core.config.state_dir.glob("pending-*"))


@scenario
async def test_connect_that_fails_goes_back_at_once(lab):
    fails = {"argv": ["nmcli", "-w", "30"], "rc": 4, "err": "Error: Connection activation failed: No secrets.\n"}
    async with lab(answers=[fails, *ALONE]) as it:
        await it.verb("net.wifi.connect", {"uuid": CAFE})
        await it.settle(lambda: states(it)[-1:] == ["failed"])
        assert nm.back("port", "wlp13s0", HOME) in it.argvs() and "No secrets" in it.events[-1]["msg"]


@pytest.mark.parametrize(
    "uuid, code", [(NOBODY, "not_found"), ("", "not_found"), (CABLE, "refused"), (HOME, "refused")]
)
@scenario
async def test_connect_only_to_a_saved_wifi_that_is_not_in_use(lab, uuid, code):
    async with lab(answers=ALONE) as it:
        await refused(it.verb("net.wifi.connect", {"uuid": uuid}), code)
        assert writes(it) == [] and it.core.changes.all() == []


# forget


@scenario
async def test_forget_one_that_is_not_in_use(lab):
    async with lab(answers=ALONE) as it:
        assert await it.verb("net.wifi.forget", {"uuid": CAFE}) is None
        assert writes(it) == [["nmcli", "connection", "delete", "uuid", CAFE]]
        await refused(it.verb("net.wifi.forget", {"uuid": WG}), "refused")


@scenario
async def test_the_one_in_use_is_deleted_at_keep_and_not_before(lab):
    async with lab(answers=ALONE) as it:
        phone = await it.ready()
        change = (await phone.act("net.wifi.forget", {"uuid": HOME}))["change"]
        await made(it)
        assert writes(it) == [["nmcli", "-w", "20", "connection", "down", "uuid", HOME]]
        assert note(it)["undo"]["run"] == [nm.back("port", "wlp13s0", HOME)]
        await phone.auth()
        await phone.act("change.keep_root", {"id": change["id"]})
        assert writes(it)[-1] == ["nmcli", "connection", "delete", "uuid", HOME]


@scenario
async def test_the_one_in_use_comes_back_without_keep(lab):
    async with lab(answers=ALONE) as it:
        await it.verb("net.wifi.forget", {"uuid": HOME})
        await made(it)
        it.pass_time(61)
        await it.settle(lambda: states(it)[-1] == "reverted")
        assert ["nmcli", "connection", "delete", "uuid", HOME] not in it.argvs()


# one at a time


@scenario
async def test_while_a_change_waits_nothing_else_of_the_network_moves(lab):
    async with lab(answers=BOTH) as it:
        await it.verb("net.wifi.connect", {"uuid": CAFE})
        await made(it)
        before = writes(it)
        for act, args in (
            ("net.wifi.connect", {"uuid": CAFE}),
            ("net.wifi.forget", {"uuid": CAFE}),
            ("net.wifi.radio", {"on": False}),
            ("net.wifi.off_for", {"minutes": 1}),
            ("net.wifi.join", {"ssid": "SG9tZQ", "hidden": False}),
            ("net.device.set", {"iface": "enp12s0", "up": False}),
            ("net.ip.set", {"uuid": CABLE, "method": "auto"}),
            ("net.dns.set", {"uuid": CABLE, "auto": True}),
            ("net.ipv6.set", {"uuid": CABLE, "method": "auto"}),
            ("net.mac.set", {"uuid": CABLE, "mac": "random"}),
            ("net.autoconnect", {"uuid": CAFE, "on": False, "priority": 0}),
            ("net.metered", {"uuid": CAFE, "value": "yes"}),
            ("net.hotspot.start", {"ssid": "x"}),
            ("net.hotspot.stop", {}),
            ("net.vpn.up", {"uuid": WG}),
            ("net.vpn.delete", {"uuid": WG}),
            ("net.vpn.import", {"kind": "wireguard", "name": "wg1"}),
            ("net.warp", {"on": True}),
            ("net.hosts.set", {"add": ["10.0.0.9 nas"]}),
            ("net.firewall.enable", {"on": True}),
            ("net.firewall.rule", {"op": "allow", "port": 80, "proto": "tcp"}),
        ):
            await refused(it.verb(act, args, {"password": "12345678", "file": "eA"}), "busy")
        assert writes(it) == before


# the password for another phone


def saved(kind="wpa-psk", hidden="no", psk="p;a:s\\s", ssid="Caf\u00e9, 5G") -> dict:
    found = shown(CAFE, **{"802_11_wireless_security__key_mgmt": kind, "802_11_wireless__hidden": hidden})
    names = "802-11-wireless-security.key-mgmt,802-11-wireless.hidden,802-11-wireless-security.psk,802-11-wireless.ssid"
    return {
        "argv": ["nmcli", "-s", "-t", "-f", names, "connection", "show", "uuid", CAFE],
        "out": found["out"] + f"802-11-wireless-security.psk:{psk}\n802-11-wireless.ssid:{ssid}\n",
    }


async def shared(it, phone) -> dict:
    answer = await phone.act("net.wifi.share", {"uuid": CAFE}, seal=phone.seal(pin=PIN))
    assert set(answer["result"]) == {"reply"}
    return phone.reply(answer["result"]["reply"])


@pytest.mark.parametrize(
    "answer, password, qr",
    [
        (saved(), "p;a:s\\s", "WIFI:T:WPA;S:Caf\u00e9\\, 5G;P:p\\;a\\:s\\\\s;;"),
        # WPA3 is `WPA` too: nmcli writes it so into its own code, and iPhones are reported to know no `SAE`
        (saved("sae", "yes", "secret123", "x"), "secret123", "WIFI:T:WPA;S:x;P:secret123;H:true;;"),
        (saved("", "no", "", "Open"), "", "WIFI:T:nopass;S:Open;;"),
        (saved(ssid="x\n802-11-wireless-security.psk:forged"), "p;a:s\\s", "WIFI:T:WPA;S:x;P:p\\;a\\:s\\\\s;;"),
    ],
)
@scenario
async def test_share(lab, answer, password, qr):
    async with lab(answers=[answer, *ALONE]) as it:
        assert await shared(it, await it.ready()) == {"password": password, "qr": qr}


@scenario
async def test_the_shared_password_is_written_nowhere(lab, capfd):
    async with lab(answers=[saved(psk="Geheim-1234"), *ALONE]) as it:
        assert (await shared(it, await it.ready()))["password"] == "Geheim-1234"
        files = [p for p in it.folder.rglob("*") if p.is_file() and p.suffix != ".pem" and p.parent != it.fixtures]
        assert "Geheim-1234" not in "".join(p.read_text() for p in files)
        captured = capfd.readouterr()
        assert "Geheim-1234" not in captured.out + captured.err


_FAILS = {"argv": ["nmcli", "-s"], "rc": 1, "err": "Error: 'Geheim-1234' is not valid.\n"}


@pytest.mark.parametrize(
    "answer, code", [(saved(psk=""), "failed"), (saved("wpa-eap"), "not_supported"), (_FAILS, "failed")]
)
@scenario
async def test_nothing_to_share(lab, answer, code):
    async with lab(answers=[answer, *ALONE]) as it:
        error = await refused(shared(it, await it.ready()), code)
        assert "Geheim" not in error.msg
