"""net.firewall.rule: a rule, its way back, and the one for SSH that stays."""

import base64
import json
import os

import pytest

from vpc.root.verbs import firewall
from vpc.tests.data.root_verbs.firewall import ACTIVE, INACTIVE, WITH_SSH, pc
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


@pytest.mark.parametrize(
    "args, words",
    [
        ({"port": 3000, "proto": "tcp"}, ["3000/tcp"]),
        ({"port": 3000, "proto": "udp", "from": "any"}, ["3000/udp"]),
        (
            {"port": 3000, "proto": "tcp", "from": "192.168.29.7/24"},
            ["proto", "tcp", "from", "192.168.29.0/24", "to", "any", "port", "3000"],
        ),
        (
            {"port": 3000, "proto": "tcp", "from": "fd00::7"},
            ["proto", "tcp", "from", "fd00::7", "to", "any", "port", "3000"],
        ),
    ],
)
@scenario
async def test_a_new_rule_and_its_way_back(lab, files, args, words):
    async with lab(answers=pc()) as it:
        await it.verb("net.firewall.rule", {"op": "allow", **args})
        await made(it)
        assert writes(it) == [["ufw", "allow", *words]]
        saved = note(it)["undo"]
        assert saved["run"] == [["ufw", "reload"]] and list(saved["files"]) == list(files)
        for path in files:
            with open(path, "rb") as file:
                assert base64.b64decode(saved["files"][path]["b64"]) == file.read()
            assert saved["files"][path]["mode"] == 0o640


@scenario
async def test_the_way_back_puts_ufws_files_back_and_loads_them(lab, files):
    async with lab(answers=pc()) as it:
        await it.verb("net.firewall.rule", {"op": "allow", "port": 3000, "proto": "tcp"})
        await made(it)
        it.pass_time(61)
        await it.settle(lambda: states(it)[-1] == "reverted")
        lines = [json.loads(line) for line in (it.folder / "state" / "exec.log").read_text().splitlines()]
        steps = [line.get("restore") or line["argv"] for line in lines]
        assert [s for s in steps if s in files or s == ["ufw", "reload"]] == [*files, ["ufw", "reload"]]


@scenario
async def test_delete(lab):
    rule = "ufw allow from 192.168.29.0/24 to any port 3000 proto tcp\n"
    async with lab(answers=pc(ACTIVE, WITH_SSH + rule)) as it:
        args = {"op": "delete", "port": 3000, "proto": "tcp"}
        await refused(it.verb("net.firewall.rule", args), "not_found")  # that one is for a network only
        await it.verb("net.firewall.rule", {**args, "from": "192.168.29.0/24"})
        await made(it)
        words = ["proto", "tcp", "from", "192.168.29.0/24", "to", "any", "port", "3000"]
        assert writes(it) == [["ufw", "delete", "allow", *words]]


@pytest.mark.parametrize("shared", [False, True])
@scenario
async def test_the_rule_for_ssh_stays_while_the_firewall_is_on(lab, shared):
    args = {"op": "delete", "port": 22, "proto": "tcp"}
    async with lab(shared=shared, answers=pc(ACTIVE, WITH_SSH)) as it:
        phone = await it.ready()
        await refused(phone.act("net.firewall.rule", args, seal=phone.seal(pin=PIN)), "refused")
        assert writes(it) == []
    second = WITH_SSH + "ufw allow from 192.168.29.0/24 to any port 22 proto tcp\n"
    for answers in (pc(ACTIVE, second), pc(INACTIVE, WITH_SSH)):
        async with lab(shared=shared, answers=answers) as it:
            await it.verb("net.firewall.rule", args)


@pytest.mark.parametrize("source", ["router", "192.168.1.0/33", "-1", "1.2.3.4 to any", "::1/200"])
@scenario
async def test_from_is_an_address(lab, source):
    async with lab(answers=pc()) as it:
        args = {"op": "allow", "port": 80, "proto": "tcp", "from": source}
        await refused(it.verb("net.firewall.rule", args), "bad_args")
        assert writes(it) == []


@scenario
async def test_a_rule_that_is_there(lab):
    async with lab(answers=pc(ACTIVE, WITH_SSH)) as it:
        await refused(it.verb("net.firewall.rule", {"op": "allow", "port": 22, "proto": "tcp"}), "refused")
