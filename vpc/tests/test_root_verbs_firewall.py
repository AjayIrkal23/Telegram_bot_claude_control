"""net.ports, net.firewall.*: what listens, what would close, and never a firewall that shuts SSH out."""

import os

import pytest

from vpc.root.verbs import firewall
from vpc.root.verbs.ports import listening
from vpc.tests.data.root_verbs.firewall import ACTIVE, HEAD, INACTIVE, MANY, WITH_SSH, pc
from vpc.tests.data.root_verbs.network import (
    made,  # noqa: F401
    note,
)
from vpc.tests.fixtures.rootlab import PIN, browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import states


def writes(it) -> list[list[str]]:
    reads = [answer["argv"] for answer in pc()]
    return [argv for argv in it.argvs() if argv not in reads and argv[0] not in ("busctl", "systemd-run", "systemctl")]


@pytest.fixture(autouse=True)
def files(tmp_path, monkeypatch):
    """ufw's own files, which only root can read."""
    paths = tuple(str(tmp_path / name) for name in ("user.rules", "user6.rules"))
    for path in paths:
        with open(path, "w") as file:
            file.write(f"*filter\n### {path}\nCOMMIT\n")
        os.chmod(path, 0o640)
    monkeypatch.setattr(firewall, "RULES", paths)
    (tmp_path / "ufw").write_text('# set to yes\nDEFAULT_INPUT_POLICY="DROP"\nDEFAULT_OUTPUT_POLICY="ACCEPT"\n')
    monkeypatch.setattr(firewall, "DEFAULTS", str(tmp_path / "ufw"))
    return paths


@scenario
async def test_ports(lab):
    async with lab(answers=pc()) as it:
        rows = (await it.verb("net.ports"))["rows"]
        assert len(rows) == 12 and all(set(r) == {"proto", "addr", "port", "process", "pid", "user"} for r in rows)
        assert rows[1] == {
            "proto": "udp",
            "addr": "127.0.0.53%lo",
            "port": 53,
            "process": "systemd-resolve",
            "pid": 901,
            "user": rows[1]["user"],
        }
        assert rows[4]["user"] == "root" and rows[4]["process"] == "sshd"  # pid 1
        assert rows[6]["process"] == "node /srv/x.js" and rows[6]["addr"] == "*"
        assert rows[2]["addr"] == "fe80::6d02:8b0c:93a2:aa53%wlp13s0"
        assert rows[3]["process"] == "" and rows[3]["pid"] is None and rows[3]["user"] == ""


def test_lines_that_are_none():
    assert (
        listening("\nLISTEN\ntcp LISTEN 0 1\ntcp LISTEN 0 1 0.0.0.0:http 0.0.0.0:*\nraw UNCONN 0 0 0.0.0.0:1 *:*\n")
        == []
    )


@scenario
async def test_status_while_it_is_off(lab):
    """girni as it is: rules only for 5900 to 5903. Docker's port, loopback and what ufw lets in are not in the list."""
    async with lab(shared=True, answers=pc()) as it:
        assert await it.verb("net.firewall.status") == {
            "active": False,
            "default_in": "deny",
            "rules": [{"op": "allow", "port": "5900:5903", "proto": "tcp", "from": ""}],
            "ssh_allowed": False,
            "would_close": [
                {"port": 22, "proto": "tcp", "process": "sshd"},
                {"port": 3000, "proto": "tcp", "process": "node /srv/x.js"},
                {"port": 11434, "proto": "tcp", "process": "ollama"},
                {"port": 51820, "proto": "udp", "process": ""},
            ],
        }


@scenario
async def test_status_while_it_is_on(lab):
    async with lab(answers=pc(ACTIVE, WITH_SSH)) as it:
        seen = await it.verb("net.firewall.status")
        assert seen["active"] and seen["ssh_allowed"] and seen["default_in"] == "deny"
        assert 22 not in [row["port"] for row in seen["would_close"]]
    async with lab(answers=pc(ACTIVE.replace("deny (in", "allow (in"), HEAD + "(None)\n")) as it:
        seen = await it.verb("net.firewall.status")
        assert seen["default_in"] == "allow" and seen["would_close"] == [] and not seen["ssh_allowed"]


@scenario
async def test_loopback_written_as_ipv6_is_not_for_other_pcs(lab):
    """Java programs listen on [::ffff:127.0.0.1]; Python before 3.13 does not call that loopback."""
    ss = 'tcp LISTEN 0 50 [::ffff:127.0.0.1]:6942 *:* users:(("java",pid=5,fd=9))\n'
    ss += 'tcp LISTEN 0 50 [::ffff:192.168.29.133]:8099 *:* users:(("java",pid=5,fd=10))\n'
    async with lab(answers=pc(ss=ss)) as it:
        assert [row["port"] for row in (await it.verb("net.firewall.status"))["would_close"]] == [8099]


@scenario
async def test_a_firewall_that_says_nothing(lab):
    async with lab(answers=pc("ERROR: problem running iptables\n")) as it:
        for act, args in (
            ("net.firewall.status", {}),
            ("net.firewall.enable", {"on": True}),
            ("net.firewall.rule", {"op": "allow", "port": 80, "proto": "tcp"}),
        ):
            await refused(it.verb(act, args), "failed")
        assert writes(it) == []


def test_every_form_in_which_ufw_writes_a_rule():
    found = firewall.rules(MANY)
    assert found[:5] == [
        {"op": "allow", "port": 22, "proto": "tcp", "from": ""},
        {"op": "allow", "port": 2222, "proto": "", "from": ""},
        {"op": "allow", "port": 3000, "proto": "tcp", "from": "192.168.29.0/24"},
        {"op": "deny", "port": 443, "proto": "", "from": "10.0.0.0/8"},
        {"op": "deny", "port": 25, "proto": "tcp", "from": ""},
    ]
    assert [rule["port"] for rule in found[5:]] == [
        "OpenSSH",
        "Apache Full",
        "on eth0 to any port 80 proto tcp",
        "any",
    ]
    assert found[8]["from"] == "192.168.29.7"


@pytest.mark.parametrize(
    "lines, answer",
    [
        ("ufw allow 22/tcp", True),
        ("ufw allow 22", True),
        ("ufw limit 22/tcp", True),
        ("ufw allow 20:30/tcp", True),
        ("ufw allow 22,80,443/tcp", True),
        ("ufw allow from 192.168.29.0/24 to any port 22 proto tcp", True),
        ("ufw deny from 10.0.0.1 to any port 22\nufw allow 22", True),
        ("ufw allow 22/udp", False),
        ("ufw allow 2222/tcp", False),
        ("ufw allow 220:230/tcp", False),
        ("ufw deny 22/tcp\nufw allow 22/tcp", False),  # the first that fits decides
        ("ufw deny 1:1024/tcp\nufw allow 22/tcp", False),
        ("ufw deny to any\nufw allow 22/tcp", False),
        ("ufw allow in on eth1 to any port 22 proto tcp", False),
        ("ufw allow to 10.0.0.5 port 22 proto tcp", False),
        ("ufw allow from any port 22 to any", False),
        ("ufw allow out 22/tcp", False),
        ("ufw route allow 22/tcp", False),
        ("ufw allow OpenSSH", False),
        ("ufw allow 80/tcp comment 22", False),
        ("(None)", False),
    ],
)
def test_whether_ssh_has_a_rule(lines, answer):
    assert firewall.allowed(firewall.rules(HEAD + lines + "\n"), 22, "tcp") is answer


# on and off


@scenario
async def test_on_only_with_a_rule_for_ssh(lab):
    for shared in (False, True):
        async with lab(shared=shared, answers=pc()) as it:
            error = await refused(it.verb("net.firewall.enable", {"on": True}), "refused")
            assert "22" in error.msg and writes(it) == [] and it.core.changes.all() == []


@pytest.mark.parametrize(
    "on, status, there, back", [(True, INACTIVE, "enable", "disable"), (False, ACTIVE, "disable", "enable")]
)
@scenario
async def test_on_and_off_go_back(lab, on, status, there, back):
    async with lab(answers=pc(status, WITH_SSH)) as it:
        assert (await it.verb("net.firewall.enable", {"on": on}))["change"]["kind"] == "rev"
        await made(it)
        assert writes(it) == [["ufw", "--force", there]]
        assert note(it)["undo"]["run"] == [["ufw", "--force", back]]
        it.pass_time(61)
        await it.settle(lambda: states(it)[-1] == "reverted")
        assert writes(it)[-1] == ["ufw", "--force", back]


@scenario
async def test_already_so(lab):
    async with lab(answers=pc(ACTIVE, WITH_SSH)) as it:
        await refused(it.verb("net.firewall.enable", {"on": True}), "refused")
    async with lab(answers=pc()) as it:
        await refused(it.verb("net.firewall.enable", {"on": False}), "refused")
        assert writes(it) == []
