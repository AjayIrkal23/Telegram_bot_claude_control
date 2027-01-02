"""net.wifi.join and net.hotspot.*: neither the name of the network nor its password stands in a command, and what a
stranger's network is called cannot write into NetworkManager's file."""

import configparser
import re

import pytest

from vpc.common.protocol import b64u
from vpc.root.verbs import join, nm
from vpc.tests.data.root_verbs.network import (  # noqa: F401
    ALONE,
    HOME,
    made,
    nm_reads,
    note,
    writes,
    written,
)
from vpc.tests.fixtures.rootlab import PIN, browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import states

SECRET = {"password": "Geheim 1234\\"}
LIST = ["nmcli", "-t", "-f", "SSID-HEX,SECURITY", "device", "wifi", "list"]


def seen(*rows) -> dict:
    return {"argv": LIST, "out": "".join(f"{ssid.encode().hex().upper()}:{kind}\n" for ssid, kind in rows)}


def parsed(data: bytes) -> configparser.ConfigParser:
    out = configparser.RawConfigParser(delimiters="=", comment_prefixes=("#",), strict=True)
    out.optionxform = str
    out.read_string(data.decode())
    return out


@scenario
async def test_join_and_keep(lab, written):
    async with lab(answers=[seen(("Caf\u00e9", "WPA2"), ("Other", "WPA3")), *ALONE]) as it:
        phone, files = await it.ready(), written(it)
        args = {"ssid": b64u("Caf\u00e9".encode()), "hidden": False}
        change = (await phone.act("net.wifi.join", args, seal=phone.seal(secret=SECRET)))["change"]
        assert change["what"] == "Wi-Fi Caf\u00e9"
        await made(it)
        ((path, (data, mode)),) = files.items()
        uuid = re.fullmatch(r"/run/NetworkManager/system-connections/vpc-([0-9a-f-]{36})\.nmconnection", path)[1]
        profile = parsed(data)
        assert mode == 0o600 and dict(profile["connection"]) == {
            "id": "Caf\u00e9",
            "uuid": uuid,
            "type": "wifi",
            "autoconnect": "false",
        }
        assert dict(profile["wifi"]) == {"mode": "infrastructure", "ssid": "67;97;102;195;169;"}
        assert dict(profile["wifi-security"]) == {"key-mgmt": "wpa-psk", "psk": "Geheim 1234\\\\"}
        assert writes(it) == [
            ["mkdir", "-p", "-m", "0755", "--", "/run/NetworkManager/system-connections"],
            ["nmcli", "connection", "load", path],
            ["nmcli", "-w", "30", "connection", "up", "uuid", uuid, "ifname", "wlp13s0"],
        ]
        assert next(argv for argv in it.argvs() if "CheckpointCreate" in argv)[-1] == "2"  # it takes the profile back
        assert note(it)["undo"]["run"] == [nm.back("gone", uuid), nm.back("port", "wlp13s0", HOME)]
        await phone.auth()
        await phone.act("change.keep_root", {"id": change["id"]})
        assert writes(it)[-1] == ["nmcli", "connection", "modify", "uuid", uuid, "connection.autoconnect", "yes"]
        text = "".join(" ".join(argv) for argv in it.argvs())
        assert "Caf" not in text and "Geheim" not in text


@scenario
async def test_the_password_is_written_nowhere_else(lab, capfd):
    fails = {"argv": ["nmcli", "connection", "load"], "rc": 1, "err": "Error: 'Geheim 1234' is not valid.\n"}
    async with lab(answers=[fails, seen(("x", "WPA2")), *ALONE]) as it:
        phone = await it.ready()
        args = {"ssid": b64u(b"x"), "hidden": False}
        await phone.act("net.wifi.join", args, seal=phone.seal(secret=SECRET))
        await it.settle(lambda: states(it)[-1:] == ["failed"])
        files = [p for p in it.folder.rglob("*") if p.is_file() and p.suffix != ".pem" and p.parent != it.fixtures]
        captured = capfd.readouterr()
        assert "Geheim" not in "".join(p.read_text() for p in files) + captured.out + captured.err + str(it.events)
        assert it.audit("act")[-1]["detail"] == {"act": "net.wifi.join", "args": args}


@pytest.mark.parametrize(
    "rows, secret, security",
    [
        ([("x", "WPA1 WPA2")], SECRET, {"key-mgmt": "wpa-psk"}),
        ([("x", "WPA2 WPA3")], SECRET, {"key-mgmt": "wpa-psk"}),
        ([("x", "WPA3")], SECRET, {"key-mgmt": "sae"}),
        ([("x", "OWE")], {}, {"key-mgmt": "owe"}),
        ([("x", "")], {}, None),
        ([("x", ""), ("x", "WPA2")], SECRET, {"key-mgmt": "wpa-psk"}),  # an open one of the same name is a trap
    ],
)
@scenario
async def test_the_network_says_what_it_wants(lab, written, rows, secret, security):
    async with lab(answers=[seen(*rows), *ALONE]) as it:
        files = written(it)
        await it.verb("net.wifi.join", {"ssid": b64u(b"x"), "hidden": False}, secret)
        await made(it)
        ((data, _),) = files.values()
        got = parsed(data)
        assert got.has_section("wifi-security") == bool(security)
        if security:
            assert {k: v for k, v in got["wifi-security"].items() if k != "psk"} == security


@pytest.mark.parametrize(
    "rows, secret, code",
    [
        ([("y", "WPA2")], SECRET, "not_found"),
        ([("x", "WPA2 802.1X")], SECRET, "not_supported"),
        ([("x", "WEP")], SECRET, "not_supported"),
        ([("x", "")], SECRET, "refused"),  # he expects a protected one
        ([("x", "WPA2")], {}, "bad_args"),
        ([("x", "WPA2")], {"password": "short"}, "bad_args"),
        ([("x", "WPA2")], {"password": "a" * 64}, None),
        ([("x", "WPA2")], {"password": "g" * 64}, "bad_args"),
        ([("x", "WPA2")], {"password": "12345678\npsk=other"}, "bad_args"),
        ([("x", "WPA2")], {"password": 12345678}, "bad_args"),
    ],
)
@scenario
async def test_what_cannot_be_joined(lab, rows, secret, code):
    async with lab(answers=[seen(*rows), *ALONE]) as it:
        work = it.verb("net.wifi.join", {"ssid": b64u(b"x"), "hidden": False}, secret)
        if code:
            await refused(work, code)
            assert writes(it) == [] and it.core.changes.all() == []
        else:
            await work


@pytest.mark.parametrize("ssid", ["", "!!", b64u(b"a" * 33)])
@scenario
async def test_what_is_no_name_of_a_network(lab, ssid):
    async with lab(answers=ALONE) as it:
        await refused(it.verb("net.wifi.join", {"ssid": ssid, "hidden": False}, SECRET), "bad_args")


@scenario
async def test_hidden(lab, written):
    async with lab(answers=[seen(("other", "WPA2")), *ALONE]) as it:
        files = written(it)
        await it.verb("net.wifi.join", {"ssid": b64u(b"x"), "hidden": True}, SECRET)
        await made(it)
        ((data, _),) = files.values()
        assert parsed(data)["wifi"]["hidden"] == "true" and parsed(data)["wifi-security"]["key-mgmt"] == "wpa-psk"


NASTY = [
    b"x\n[ipv4]\nmethod=manual",
    b"\xff\xfe\x00;",
    b"12;34;",
    b" \\s blank ",
    b"[connection]",
    b"#;=\"'`$(id)",
    "\u202egnp.exe".encode(),
]


@pytest.mark.parametrize("ssid", NASTY)
def test_a_strangers_name_stays_a_name(ssid):
    """Read back by NetworkManager's own reader, which changes nothing and asks nobody."""
    uuid = "6f2b1f0e-5f0c-4a55-9d9f-111111111111"
    data = join.keyfile(uuid, ssid.decode("utf-8", "replace"), ssid, {"key-mgmt": "wpa-psk", "psk": " a\\b;\"c'd "})
    assert parsed(data).sections() == ["connection", "wifi", "wifi-security", "ipv4", "ipv6"]
    found = nm_reads(data)
    assert found["uuid"] == uuid and found["method"] == "auto" and found["autoconnect"] is False
    assert found["psk"] == " a\\b;\"c'd " and bytes(found["ssid"]) == ssid


@pytest.mark.parametrize(
    "security, ap",
    [
        ({}, False),
        ({"key-mgmt": "owe"}, False),
        ({"key-mgmt": "sae", "psk": "12345678"}, False),
        ({"key-mgmt": "wpa-psk", "psk": "a" * 64}, False),
        ({"key-mgmt": "wpa-psk", "psk": "12345678", "proto": "rsn;", "pairwise": "ccmp;", "group": "ccmp;"}, True),
    ],
)
def test_networkmanager_takes_every_kind_of_network(security, ap):
    found = nm_reads(join.keyfile("6f2b1f0e-5f0c-4a55-9d9f-111111111111", "x", b"x", security, ap=ap))
    assert (found["key-mgmt"], found["psk"]) == (security.get("key-mgmt"), security.get("psk"))
    assert (found["mode"], found["method"]) == (("ap", "shared") if ap else ("infrastructure", "auto"))
