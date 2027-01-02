"""net.firewall.rule, delete: ufw takes a rule only by the words it was written with, and says so only in words."""

import json
import subprocess

import pytest

from vpc.tests.data.root_verbs.firewall import ACTIVE, WITH_SSH, pc
from vpc.tests.data.root_verbs.network import made  # noqa: F401
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import states
from vpc.tests.test_root_verbs_firewall import files, writes  # noqa: F401

# ufw deletes a rule only when its action and logging are named as they are. Otherwise it says "Could not delete
# non-existent rule" and ends with 0, and the rule is still there
_NETWORK = ["proto", "tcp", "from", "192.168.29.0/24", "to", "any", "port", "3000"]
NARROW = [
    ("ufw limit 2222/tcp", {"port": 2222, "proto": "tcp"}, ["limit", "2222/tcp"]),
    ("ufw allow log 2222/tcp", {"port": 2222, "proto": "tcp"}, ["allow", "log", "2222/tcp"]),
    ("ufw limit log-all 2222/tcp comment 'log me'", {"port": 2222, "proto": "tcp"}, ["limit", "log-all", "2222/tcp"]),
    (
        "ufw allow log from 192.168.29.0/24 to any port 3000 proto tcp",
        {"port": 3000, "proto": "tcp", "from": "192.168.29.0/24"},
        ["allow", "log", *_NETWORK],
    ),
    # a rule without a protocol, as `ufw allow 80` writes it: it is deleted without one
    ("ufw allow 5001", {"port": 5001}, ["allow", "5001"]),
    (
        "ufw allow from 192.168.29.0/24 to any port 80",
        {"port": 80, "from": "192.168.29.0/24"},
        ["allow", "from", "192.168.29.0/24", "to", "any", "port", "80"],
    ),
]


@pytest.mark.parametrize("line, args, words", NARROW)
@scenario
async def test_delete_names_the_rule_as_ufw_wrote_it(lab, line, args, words):
    async with lab(answers=pc(ACTIVE, f"{WITH_SSH}{line}\n")) as it:
        await it.verb("net.firewall.rule", {"op": "delete", **args})
        await made(it)
        assert writes(it) == [["ufw", "delete", *words]]


# ufw's own reader, as `ufw` runs it. It is a module of the system, so with the system's Python
_MATCH = """
import gettext, json, shlex, sys
gettext.install("ufw")
import ufw.common, ufw.parser
parser = ufw.parser.UFWParser()
for name in ("allow", "limit", "delete"):
    parser.register_command(ufw.parser.UFWCommandRule(name))
def rule(words):
    found = parser.parse_command(words).data["rule"]
    found.normalize()
    return found
stored, given = json.loads(sys.argv[1])
print(ufw.common.UFWRule.match(rule(shlex.split(stored)[1:]), rule(["delete", *given])))
"""


@pytest.mark.parametrize("line, args, words", NARROW)
def test_ufw_itself_takes_those_words_for_that_rule(line, args, words):
    done = subprocess.run(
        ["/usr/bin/python3", "-I", "-B", "-c", _MATCH, json.dumps([line, words])], capture_output=True, timeout=30
    )
    if b"No module named 'ufw'" in done.stderr:
        pytest.skip("ufw is not installed")
    # 0: the same rule. -2: but for its comment, which ufw passes over when none is named
    assert done.stdout.strip() in (b"0", b"-2"), done.stderr.decode()[-500:]


@scenario
async def test_only_a_delete_may_leave_the_protocol_out(lab):
    async with lab(answers=pc(ACTIVE, WITH_SSH + "ufw allow 80/tcp\n")) as it:
        await refused(it.verb("net.firewall.rule", {"op": "allow", "port": 8081}), "bad_args")
        await refused(it.verb("net.firewall.rule", {"op": "delete", "port": 80}), "not_found")  # that one is for tcp
        assert writes(it) == []


@scenario
async def test_the_one_rule_for_ssh_stays_also_without_a_protocol(lab):
    async with lab(answers=pc(ACTIVE, "Added user rules:\nufw allow 22\n")) as it:
        await refused(it.verb("net.firewall.rule", {"op": "delete", "port": 22}), "refused")
        assert writes(it) == []


NOTHING = "Could not delete non-existent rule\nCould not delete non-existent rule (v6)\n"


@pytest.mark.parametrize(
    "said, state",
    [
        (NOTHING, "failed"),
        ("Rule deleted\nCould not delete non-existent rule (v6)\n", "pending"),  # there was none for IPv6
        ("Rules updated\nRules updated (v6)\n", "pending"),  # while the firewall is off
    ],
)
@scenario
async def test_a_delete_that_changed_nothing_is_not_reported_as_done(lab, said, state):
    answers = [{"argv": ["ufw", "delete"], "out": said}, *pc(ACTIVE, WITH_SSH + "ufw allow 3000/tcp\n")]
    async with lab(answers=answers) as it:
        await it.verb("net.firewall.rule", {"op": "delete", "port": 3000, "proto": "tcp"})
        await it.settle(lambda: states(it)[-1:] != [] and states(it)[-1] != "applying")
        assert states(it)[-1] == state
