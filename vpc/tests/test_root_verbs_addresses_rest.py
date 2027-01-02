"""net.ip.set, net.dns.set, net.ipv6.set: what the page does not show of a connection stays as it is, and what
NetworkManager would refuse is refused before anything is tried."""

import subprocess

import pytest

from vpc.tests.data.root_verbs.network import (
    ALONE,
    CABLE,
    HOME,
    WIRED,
    made,  # noqa: F401
    note,
    writes,
)
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.test_root_verbs_addresses import both, modify, v4, v6

GIRNI = {"method": "manual", "address": "192.168.29.133", "prefix": 24, "gateway": "192.168.29.254", "dns": ["8.8.8.8"]}


def given(argv: list[str], name: str) -> str | None:
    return argv[argv.index(name) + 1] if name in argv else None


@pytest.mark.parametrize(
    "old, new",
    [
        ("192.168.29.133/24, 10.0.0.5/8, 172.20.0.1/16", "192.168.29.133/24,10.0.0.5/8,172.20.0.1/16"),
        ("192.168.29.99/24, 192.168.29.133/24", "192.168.29.133/24"),  # the second becomes the first
        ("192.168.29.99/24", "192.168.29.133/24"),
        ("", "192.168.29.133/24"),
    ],
)
@scenario
async def test_the_other_addresses_of_a_connection_stay(lab, old, new):
    """The page shows and changes the first one. Colleagues may use the others."""
    there = v4(CABLE, "manual", old, "192.168.29.1", "8.8.8.8", "yes")
    async with lab(shared=True, answers=[there, *WIRED]) as it:
        await it.verb("net.ip.set", {"uuid": CABLE, **GIRNI})
        await made(it)
        assert given(writes(it)[0], "ipv4.addresses") == new
        assert given(note(it)["undo"]["run"][0], "ipv4.addresses") == old


@scenario
async def test_automatic_once_more_leaves_his_dns_servers(lab):
    """The sheet Address says nothing of DNS while it is on Automatic."""
    async with lab(answers=[v4(dns="1.1.1.1", own="yes"), *ALONE]) as it:
        await it.verb("net.ip.set", {"uuid": HOME, "method": "auto"})
        await made(it)
        assert "ipv4.dns" not in writes(it)[0] and "ipv4.ignore-auto-dns" not in writes(it)[0]


@scenario
async def test_from_an_own_address_to_automatic_dns_comes_by_itself_too(lab):
    there = v4(method="manual", addresses="192.168.1.20/24", gateway="192.168.1.1", dns="1.1.1.1", own="yes")
    async with lab(answers=[there, *ALONE]) as it:
        await it.verb("net.ip.set", {"uuid": HOME, "method": "auto"})
        await made(it)
        assert given(writes(it)[0], "ipv4.dns") == "" and given(writes(it)[0], "ipv4.ignore-auto-dns") == "no"


@scenario
async def test_ipv6_off_with_a_search_domain(lab):
    """NetworkManager takes no `ipv6.dns-search` where IPv6 is off, so it has to go and to come back."""
    async with lab(answers=[v6(search="office.lan"), *ALONE]) as it:
        await it.verb("net.ipv6.set", {"uuid": HOME, "method": "disabled"})
        await made(it)
        assert writes(it)[0] == modify(HOME, "ipv6.method", "disabled", "ipv6.dns-search", "")
        assert note(it)["undo"]["run"][0] == modify(HOME, "ipv6.method", "auto", "ipv6.dns-search", "office.lan")


@pytest.mark.parametrize("method", ["disabled", "shared", "link-local"])
@scenario
async def test_a_dns_server_for_a_connection_without_ipv4(lab, method):
    async with lab(answers=[both(v4(method=method), v6()), *ALONE]) as it:
        work = it.verb("net.dns.set", {"uuid": HOME, "auto": False, "dns": ["1.1.1.1"]})
        assert "IPv4" in (await refused(work, "refused")).msg and writes(it) == []
        await it.verb("net.dns.set", {"uuid": HOME, "auto": False, "dns": ["2606:4700:4700::1111"]})


# the rules of NetworkManager that the two tests before build on, asked of its own library
_VERIFY = """
import sys, gi
gi.require_version("NM", "1.0")
from gi.repository import NM
found = NM.SimpleConnection.new()
own = NM.SettingConnection.new()
own.props.id, own.props.uuid, own.props.type = "x", "6f2b1f0e-5f0c-4a55-9d9f-111111111111", "802-3-ethernet"
four, six = NM.SettingIP4Config.new(), NM.SettingIP6Config.new()
four.props.method, six.props.method = sys.argv[1:3]
if sys.argv[3]: four.add_dns(sys.argv[3])
if sys.argv[4]: six.add_dns_search(sys.argv[4])
for part in (own, NM.SettingWired.new(), four, six): found.add_setting(part)
try:
    print(found.verify())
except Exception as error:
    print(error)
"""


@pytest.mark.parametrize(
    "words, said",
    [
        (("auto", "auto", "1.1.1.1", "office.lan"), "True"),
        (("auto", "disabled", "1.1.1.1", ""), "True"),
        (("auto", "disabled", "", "office.lan"), "ipv6.dns-search"),
        (("disabled", "auto", "1.1.1.1", ""), "ipv4.dns"),
        (("shared", "auto", "1.1.1.1", ""), "ipv4.dns"),
        (("link-local", "auto", "1.1.1.1", ""), "ipv4.dns"),
    ],
)
def test_networkmanager_says_so_itself(words, said):
    done = subprocess.run(["/usr/bin/python3", "-I", "-B", "-c", _VERIFY, *words], capture_output=True, timeout=30)
    if b"Namespace NM not available" in done.stderr:
        pytest.skip("gir1.2-nm-1.0 is not installed")
    assert said in done.stdout.decode(), done.stderr.decode()[-500:]
