"""net.hotspot.*: only beside a cable, and never by itself after a restart."""

import configparser

import pytest

from vpc.root.verbs import nm
from vpc.tests.data.root_verbs.network import (  # noqa: F401
    ALONE,
    BOTH,
    CABLE,
    HOME,
    SPOT,
    made,
    note,
    ports,
    profiles,
    routes,
    shown,
    writes,
    written,
)
from vpc.tests.fixtures.rootlab import PIN, browser, lab, refused, scenario, telegram  # noqa: F401

SECRET = {"password": "Geheim 1234\\"}


def parsed(data: bytes) -> configparser.ConfigParser:
    out = configparser.RawConfigParser(delimiters="=", comment_prefixes=("#",), strict=True)
    out.optionxform = str
    out.read_string(data.decode())
    return out


@scenario
async def test_hotspot(lab, written):
    async with lab(answers=BOTH) as it:
        files = written(it)
        await it.verb("net.hotspot.start", {"ssid": "mercy & co"}, {"password": "12345678"})
        await made(it)
        ((path, (data, mode)),) = files.items()
        got = parsed(data)
        assert got["wifi"]["mode"] == "ap" and got["ipv4"]["method"] == "shared" and mode == 0o600
        assert got["connection"]["autoconnect"] == "false" and got["connection"]["id"] == "vpc-hotspot"
        assert "mercy" not in str(it.argvs()) and "12345678" not in str(it.argvs())
        assert note(it)["undo"]["run"][-1] == nm.back("port", "wlp13s0", HOME)


@scenario
async def test_no_hotspot_on_the_only_link(lab):
    async with lab(answers=ALONE) as it:
        await refused(it.verb("net.hotspot.start", {"ssid": "x"}, {"password": "12345678"}), "not_supported")
        assert writes(it) == []


@pytest.mark.parametrize("ssid, secret", [("", SECRET), ("\u00e9" * 17, SECRET), ("a\nb", SECRET), ("x", {})])
@scenario
async def test_a_hotspot_that_cannot_be(lab, ssid, secret):
    async with lab(answers=BOTH) as it:
        await refused(it.verb("net.hotspot.start", {"ssid": ssid}, secret), "bad_args")


@pytest.mark.parametrize("name, word", [("vpc-hotspot", "delete"), ("Hotspot", "down")])
@scenario
async def test_the_hotspot_ends(lab, name, word):
    row = f"{SPOT}:802-11-wireless:yes:wlp13s0:no:{name}\n"
    answers = [
        shown(HOME, **{"802_11_wireless__mode": "infrastructure"}),
        shown(SPOT, **{"802_11_wireless__mode": "ap"}),
        profiles(home="", cable="enp12s0", more=row),
        ports(wifi=f"connected:{SPOT}", cable=f"connected:{CABLE}"),
        *routes("enp12s0"),
    ]
    async with lab(answers=answers) as it:
        await it.verb("net.hotspot.stop")
        assert writes(it) == [["nmcli", "connection", word, "uuid", SPOT]]


@scenario
async def test_an_older_hotspot_goes_with_the_one_that_ends(lab):
    """A second start, or a network that he joined meanwhile, leaves the first one behind. It would stand among the
    saved networks, with its password, until the PC starts anew."""
    old = "9d83c2cf-7852-4421-8e82-000000000001"
    rows = f"{SPOT}:802-11-wireless:yes:wlp13s0:no:vpc-hotspot\n{old}:802-11-wireless:no::no:vpc-hotspot\n"
    mode = "802_11_wireless__mode"
    answers = [
        *[shown(uuid, **{mode: kind}) for uuid, kind in ((HOME, "infrastructure"), (SPOT, "ap"), (old, "ap"))],
        profiles(home="", cable="enp12s0", more=rows),
        *BOTH,
    ]
    async with lab(answers=answers) as it:
        await it.verb("net.hotspot.stop")
        assert writes(it) == [["nmcli", "connection", "delete", "uuid", uuid] for uuid in (SPOT, old)]


@scenario
async def test_a_name_that_is_too_long_says_what_counts(lab):
    async with lab(answers=BOTH) as it:
        error = await refused(it.verb("net.hotspot.start", {"ssid": "\u00e9" * 17}, SECRET), "bad_args")
        assert "accent" in error.msg  # 17 letters are not more than 32, but 34 bytes are


@scenario
async def test_no_hotspot_to_end(lab):
    async with lab(answers=[shown(HOME, **{"802_11_wireless__mode": "infrastructure"}), *ALONE]) as it:
        await refused(it.verb("net.hotspot.stop"), "not_found")
        assert writes(it) == []


@scenario
async def test_on_a_shared_pc_it_needs_the_pin(lab):
    async with lab(shared=True, answers=BOTH) as it:
        phone = await it.ready()
        sealed = phone.seal(secret={"password": "12345678"})
        await refused(phone.act("net.hotspot.start", {"ssid": "x"}, seal=sealed), "need_pin")
        sealed = phone.seal(pin=PIN, secret={"password": "12345678"})
        assert "change" in await phone.act("net.hotspot.start", {"ssid": "x"}, seal=sealed)
