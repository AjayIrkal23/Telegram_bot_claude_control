"""net.ip.set, .dns.set, .ipv6.set, .mac.set, .autoconnect, .metered: tried in memory, written at Keep, and the undo
sets every old value again."""

import pytest

from vpc.root.verbs import nm
from vpc.tests.data.root_verbs.network import (
    ALONE,
    CABLE,
    CAFE,
    HOME,
    NOBODY,
    WG,
    WIRED,
    made,  # noqa: F401
    note,
    shown,
    writes,
)
from vpc.tests.fixtures.rootlab import PIN, browser, lab, refused, scenario, telegram  # noqa: F401


def v4(uuid=HOME, method="auto", addresses="", gateway="", dns="", own="no") -> dict:
    return shown(
        uuid,
        ipv4__method=method,
        ipv4__addresses=addresses,
        ipv4__gateway=gateway,
        ipv4__dns=dns,
        ipv4__ignore_auto_dns=own,
        ipv4__dad_timeout="-1",
    )


def v6(uuid=HOME, method="auto", addresses="", gateway="", dns="", own="no", search="") -> dict:
    return shown(
        uuid,
        ipv6__method=method,
        ipv6__addresses=addresses,
        ipv6__gateway=gateway,
        ipv6__dns=dns,
        ipv6__ignore_auto_dns=own,
        ipv6__dns_search=search,
    )


def both(first: dict, second: dict) -> dict:
    """The two in one question, as net.dns.set asks it."""
    argv = [*first["argv"][:3], f"{first['argv'][3]},{second['argv'][3]}", *first["argv"][4:]]
    return {"argv": argv, "out": first["out"] + second["out"]}


def modify(uuid, *pairs, temporary=True) -> list[str]:
    return ["nmcli", "connection", "modify", *(["--temporary"] if temporary else []), "uuid", uuid, *pairs]


REAPPLY = ["nmcli", "device", "reapply", "wlp13s0"]
AGAIN = nm.back("again", "wlp13s0", HOME)


async def kept(it, phone, change) -> None:
    await phone.auth()
    await phone.act("change.keep_root", {"id": change["id"]})


@scenario
async def test_an_own_address(lab):
    async with lab(answers=[v4(), *ALONE]) as it:
        phone = await it.ready()
        args = {"uuid": HOME, "method": "manual", "address": "192.168.29.40", "prefix": 24, "gateway": "192.168.29.1"}
        change = (await phone.act("net.ip.set", {**args, "dns": ["1.1.1.1", "8.8.8.8"]}))["change"]
        assert change["what"] == "Address of Home: 5\\G"
        await made(it)
        new = ["ipv4.method", "manual", "ipv4.addresses", "192.168.29.40/24", "ipv4.gateway", "192.168.29.1"]
        new += ["ipv4.dad-timeout", "3000", "ipv4.dns", "1.1.1.1,8.8.8.8", "ipv4.ignore-auto-dns", "yes"]
        assert writes(it) == [modify(HOME, *new), REAPPLY]
        old = ["ipv4.method", "auto", "ipv4.addresses", "", "ipv4.gateway", "", "ipv4.dad-timeout", "-1"]
        old += ["ipv4.dns", "", "ipv4.ignore-auto-dns", "no"]
        assert note(it)["undo"]["run"] == [modify(HOME, *old), AGAIN]
        await kept(it, phone, change)
        assert writes(it)[-1] == modify(HOME, *new, temporary=False)


@scenario
async def test_the_address_of_girni_and_back(lab):
    """Its old one is fixed: every part of it has to come back, and on a shared PC the PIN is asked."""
    there = v4(CABLE, "manual", "192.168.29.133/24, 10.0.0.5/8", "192.168.29.1", "8.8.8.8", "yes")
    async with lab(shared=True, answers=[there, *WIRED]) as it:
        phone, args = await it.ready(), {"uuid": CABLE, "method": "auto"}
        await refused(phone.act("net.ip.set", args), "need_pin")
        await phone.act("net.ip.set", args, seal=phone.seal(pin=PIN))
        await made(it)
        await it.again()
        old = ["ipv4.method", "manual", "ipv4.addresses", "192.168.29.133/24, 10.0.0.5/8", "ipv4.gateway"]
        old += ["192.168.29.1", "ipv4.dad-timeout", "-1", "ipv4.dns", "8.8.8.8", "ipv4.ignore-auto-dns", "yes"]
        assert writes(it)[-2:] == [modify(CABLE, *old), nm.back("again", "enp12s0", CABLE)]


@scenario
async def test_a_connection_that_is_not_in_use_only_changes_its_profile(lab):
    async with lab(answers=[v4(CAFE), *ALONE]) as it:
        phone = await it.ready()
        change = (await phone.act("net.ip.set", {"uuid": CAFE, "method": "auto"}))["change"]
        await made(it)
        assert [argv[2] for argv in writes(it)] == ["modify"] and not any("Checkpoint" in str(a) for a in it.argvs())
        await kept(it, phone, change)
        assert "--temporary" not in writes(it)[-1]


@pytest.mark.parametrize(
    "more",
    [
        {},
        {"address": "192.168.1.20"},
        {"address": "192.168.1.20/24", "prefix": 24},
        {"address": "192.168.1.0", "prefix": 24},
        {"address": "192.168.1.255", "prefix": 24},
        {"address": "127.0.0.1", "prefix": 8},
        {"address": "224.0.0.1", "prefix": 24},
        {"address": "0.0.0.0", "prefix": 8},
        {"address": "fe80::1", "prefix": 32},
        {"address": "-1", "prefix": 24},
        {"address": "192.168.1.20", "prefix": 24, "gateway": "192.168.2.1"},
        {"address": "192.168.1.20", "prefix": 24, "gateway": "192.168.1.20"},
        {"address": "192.168.1.20", "prefix": 24, "gateway": "router"},
        {"address": "192.168.1.20", "prefix": 24, "dns": ["dns.google"]},
        {"address": "192.168.1.20", "prefix": 24, "dns": ["2606:4700::1111"]},
        {"address": "192.168.1.20", "prefix": 24, "dns": ["1.1.1.1,ipv4.method"]},
    ],
)
@scenario
async def test_what_is_no_address(lab, more):
    async with lab(answers=[v4(), *ALONE]) as it:
        await refused(it.verb("net.ip.set", {"uuid": HOME, "method": "manual", **more}), "bad_args")
        assert writes(it) == []


@scenario
async def test_an_address_by_itself_cannot_be_chosen(lab):
    async with lab(answers=[v4(), *ALONE]) as it:
        args = {"uuid": HOME, "method": "auto", "address": "192.168.1.20", "prefix": 24}
        await refused(it.verb("net.ip.set", args), "bad_args")


@pytest.mark.parametrize("uuid, code", [(NOBODY, "not_found"), ("--help", "not_found"), (WG, "refused")])
@pytest.mark.parametrize(
    "act, args",
    [
        ("net.ip.set", {"method": "auto"}),
        ("net.dns.set", {"auto": True}),
        ("net.ipv6.set", {"method": "auto"}),
        ("net.mac.set", {"mac": "random"}),
        ("net.autoconnect", {"on": True, "priority": 0}),
        ("net.metered", {"value": "yes"}),
    ],
)
@scenario
async def test_only_saved_networks_and_cables(lab, act, args, uuid, code):
    async with lab(answers=ALONE) as it:
        await refused(it.verb(act, {"uuid": uuid, **args}), code)
        assert writes(it) == []


# DNS


@scenario
async def test_dns_of_both_kinds(lab):
    async with lab(answers=[both(v4(dns="9.9.9.9"), v6()), *ALONE]) as it:
        given = ["1.1.1.1", "2606:4700:4700::1111", "8.8.8.8"]
        await it.verb("net.dns.set", {"uuid": HOME, "auto": False, "dns": given})
        await made(it)
        new = ["ipv4.dns", "1.1.1.1,8.8.8.8", "ipv4.ignore-auto-dns", "yes"]
        new += ["ipv6.dns", "2606:4700:4700::1111", "ipv6.ignore-auto-dns", "yes"]
        assert writes(it) == [modify(HOME, *new), REAPPLY]
        old = ["ipv4.dns", "9.9.9.9", "ipv4.ignore-auto-dns", "no", "ipv6.dns", "", "ipv6.ignore-auto-dns", "no"]
        assert note(it)["undo"]["run"] == [modify(HOME, *old), AGAIN]


@scenario
async def test_dns_by_itself(lab):
    async with lab(answers=[both(v4(dns="9.9.9.9", own="yes"), v6(method="disabled")), *ALONE]) as it:
        await it.verb("net.dns.set", {"uuid": HOME, "auto": True})
        await made(it)
        assert writes(it)[0] == modify(HOME, "ipv4.dns", "", "ipv4.ignore-auto-dns", "no")


@scenario
async def test_dns_that_leaves_the_pc_without_any(lab):
    fixed = both(v4(method="manual", addresses="192.168.1.20/24"), v6(method="disabled"))
    async with lab(answers=[fixed, *ALONE]) as it:
        await refused(it.verb("net.dns.set", {"uuid": HOME, "auto": True}), "refused")
        args = {"uuid": HOME, "auto": False, "dns": ["2606:4700:4700::1111"]}
        await refused(it.verb("net.dns.set", args), "refused")
        for wrong in ({"auto": False}, {"auto": False, "dns": []}, {"auto": True, "dns": ["1.1.1.1"]}):
            await refused(it.verb("net.dns.set", {"uuid": HOME, **wrong}), "bad_args")
        await refused(it.verb("net.dns.set", {"uuid": HOME, "auto": False, "dns": ["fe80::1%eth0"]}), "bad_args")
        assert writes(it) == []


# IPv6


@scenario
async def test_ipv6_off_and_what_it_had(lab):
    async with lab(
        answers=[v6(method="manual", addresses="fd00::5/64", gateway="fd00::1", dns="fd00::1"), *ALONE]
    ) as it:
        await it.verb("net.ipv6.set", {"uuid": HOME, "method": "disabled"})
        await made(it)
        new = ["ipv6.method", "disabled", "ipv6.addresses", "", "ipv6.gateway", "", "ipv6.dns", ""]
        assert writes(it) == [modify(HOME, *new), REAPPLY]
        old = [
            "ipv6.method",
            "manual",
            "ipv6.addresses",
            "fd00::5/64",
            "ipv6.gateway",
            "fd00::1",
            "ipv6.dns",
            "fd00::1",
        ]
        assert note(it)["undo"]["run"][0] == modify(HOME, *old)


@scenario
async def test_ipv6_on(lab):
    async with lab(answers=[v6(method="disabled"), *ALONE]) as it:
        await it.verb("net.ipv6.set", {"uuid": HOME, "method": "auto"})
        await made(it)
        assert writes(it) == [modify(HOME, "ipv6.method", "auto"), REAPPLY]
