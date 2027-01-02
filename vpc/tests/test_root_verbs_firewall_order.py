"""net.firewall.*: ufw takes the first rule that fits, so what stands before a rule decides whether it does anything."""

import pytest

from vpc.root.verbs import firewall
from vpc.tests.data.root_verbs.firewall import ACTIVE, HEAD, INACTIVE, WITH_SSH, pc
from vpc.tests.data.root_verbs.network import made  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.test_root_verbs_firewall import files, writes  # noqa: F401

OPEN = ACTIVE.replace("deny (in", "allow (in")


@pytest.mark.parametrize(
    "before, answer",
    [
        ("ufw deny in on eth0 to any port 22 proto tcp", False),  # eth0 may be the one that he comes in by
        ("ufw reject in on eth0", False),
        ("ufw deny to 192.168.29.133 port 22 proto tcp", False),
        ("ufw deny to 192.168.29.133 port 20:30 proto tcp", False),
        ("ufw deny in on eth0 to any port 23 proto tcp", True),
        ("ufw deny in on eth0 to any port 22 proto udp", True),
        ("ufw deny in on eth0 from 10.0.0.7 to any port 22 proto tcp", True),  # one PC, not everybody
        ("ufw deny from any port 22 to any", True),  # the port of the other side
        ("ufw deny 'Apache Full'", True),
        ("ufw deny out 22/tcp", True),
    ],
)
def test_a_deny_for_one_port_of_the_pc_can_shut_ssh_out(before, answer):
    assert firewall.allowed(firewall.rules(f"{HEAD}{before}\nufw allow 22/tcp\n"), 22, "tcp") is answer
    assert firewall.allowed(firewall.rules(f"{HEAD}ufw allow 22/tcp\n{before}\n"), 22, "tcp") is True


@scenario
async def test_on_names_the_rule_that_keeps_ssh_out(lab):
    """"First allow port 22" would send him in a circle: that rule is there."""
    added = f"{HEAD}ufw deny in on eth0 to any port 22 proto tcp\nufw allow 22/tcp\n"
    async with lab(answers=pc(INACTIVE, added)) as it:
        error = await refused(it.verb("net.firewall.enable", {"on": True}), "refused")
        assert "First allow" not in error.msg and "22" in error.msg and writes(it) == []


@scenario
async def test_what_a_deny_closes_while_the_rest_is_let_in(lab):
    async with lab(answers=pc(OPEN, f"{WITH_SSH}ufw deny 3000/tcp\n")) as it:
        seen = await it.verb("net.firewall.status")
        assert seen["default_in"] == "allow" and [row["port"] for row in seen["would_close"]] == [3000]


@pytest.mark.parametrize("before", ["ufw deny 3000", "ufw reject 3000:3010/tcp", "ufw deny from any"])
@scenario
async def test_a_rule_that_would_do_nothing_is_not_reported_as_done(lab, before):
    async with lab(answers=pc(ACTIVE, f"{WITH_SSH}{before}\n")) as it:
        error = await refused(it.verb("net.firewall.rule", {"op": "allow", "port": 3000, "proto": "tcp"}), "refused")
        assert "3000/tcp" in error.msg and writes(it) == []


@pytest.mark.parametrize(
    "before",
    [
        "ufw deny 3000/tcp",  # ufw puts the new rule into the place of exactly this one
        "ufw deny 3000/udp",
        "ufw deny from 10.0.0.7 to any port 3000 proto tcp",
        "ufw deny in on eth1 to any port 3000 proto tcp",  # it still opens the others
    ],
)
@scenario
async def test_a_rule_that_does_something_is_made(lab, before):
    async with lab(answers=pc(ACTIVE, f"{WITH_SSH}{before}\n")) as it:
        await it.verb("net.firewall.rule", {"op": "allow", "port": 3000, "proto": "tcp"})
        await made(it)
        assert writes(it) == [["ufw", "allow", "3000/tcp"]]


@pytest.mark.parametrize("everywhere", ["0.0.0.0/0", "::/0", "any"])
@scenario
async def test_from_everywhere_is_no_address(lab, everywhere):
    """ufw writes such a rule without `from`, so only so is it found again."""
    async with lab(answers=pc(ACTIVE, f"{WITH_SSH}ufw allow 3000/tcp\n")) as it:
        args = {"port": 3000, "proto": "tcp", "from": everywhere}
        await refused(it.verb("net.firewall.rule", {"op": "allow", **args}), "refused")
        await it.verb("net.firewall.rule", {"op": "delete", **args})
        await made(it)
        assert writes(it) == [["ufw", "delete", "allow", "3000/tcp"]]
