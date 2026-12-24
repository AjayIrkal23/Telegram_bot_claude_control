"""net.hosts.set: an entry for the wrong name can cut the link, so the old file is kept first."""

import base64

import pytest

from vpc.root.verbs import hosts
from vpc.tests.data.root_verbs.network import (
    made,  # noqa: F401
    note,
)
from vpc.tests.fixtures.rootlab import PIN, browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import states

HOSTS = """127.0.0.1 localhost
127.0.1.1 mercy

# the office
192.168.29.133\tgirni girni.lan  # by cable
10.0.0.7 nas
::1     ip6-localhost ip6-loopback
"""


@pytest.fixture
def file(tmp_path, monkeypatch):
    path = tmp_path / "hosts"
    path.write_text(HOSTS)
    path.chmod(0o644)
    monkeypatch.setattr(hosts, "HOSTS", str(path))
    return path


@scenario
async def test_hosts_and_the_way_back(lab, file):
    async with lab() as it:
        put = {}
        it.core.runner.restore = lambda path, b64, mode: put.update({path: (base64.b64decode(b64).decode(), mode)})
        args = {"add": ["10.0.0.9 cam", "fd00::9 cam"], "remove": ["192.168.29.133 girni.lan", "10.0.0.7 NAS"]}
        await it.verb("net.hosts.set", args)
        await made(it)
        text = HOSTS.replace("192.168.29.133\tgirni girni.lan  #", "192.168.29.133 girni #").replace(
            "10.0.0.7 nas\n", ""
        )
        assert put.pop(str(file)) == (text + "10.0.0.9\tcam\nfd00::9\tcam\n", 0o644)
        saved = note(it)["undo"]
        assert saved["run"] == [] and base64.b64decode(saved["files"][str(file)]["b64"]).decode() == HOSTS
        it.pass_time(61)
        await it.settle(lambda: states(it)[-1] == "reverted")
        assert put == {str(file): (HOSTS, 0o644)}


@pytest.mark.parametrize(
    "args, code",
    [
        ({}, "bad_args"),
        ({"add": [], "remove": []}, "bad_args"),
        ({"add": ["10.0.0.9"]}, "bad_args"),
        ({"add": ["cam 10.0.0.9"]}, "bad_args"),
        ({"add": ["10.0.0.9 cam\n1.2.3.4 pc.docketrun.in"]}, "bad_args"),
        ({"add": ["10.0.0.9 cam #x"]}, "bad_args"),
        ({"add": ["10.0.0.9 -cam"]}, "bad_args"),
        ({"add": ["10.0.0.7 nas"]}, "refused"),
        ({"remove": ["127.0.0.1 localhost"]}, "refused"),
        ({"remove": ["127.0.1.1 mercy"]}, "refused"),
        ({"remove": ["::1 ip6-loopback"]}, "refused"),
        ({"remove": ["10.0.0.7 nobody"]}, "not_found"),
    ],
)
@scenario
async def test_entries_that_are_not_taken(lab, file, args, code):
    async with lab() as it:
        await refused(it.verb("net.hosts.set", args), code)
        assert it.core.changes.all() == [] and file.read_text() == HOSTS


@scenario
async def test_what_another_program_wrote_meanwhile_stays(lab, file):
    async with lab() as it:
        put = []
        it.core.runner.restore = lambda path, b64, mode: put.append(base64.b64decode(b64).decode())
        await it.verb("net.hosts.set", {"add": ["10.0.0.9 cam"]})
        file.write_text(HOSTS + "10.0.0.8 new\n")
        await made(it)
        assert put == [HOSTS + "10.0.0.8 new\n10.0.0.9\tcam\n"]
