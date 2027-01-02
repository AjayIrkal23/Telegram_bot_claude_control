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


@pytest.mark.parametrize(
    "text",
    [
        "127.0.0.1 localhost\r\n10.0.0.7 nas\r\n",  # written on Windows
        "# before\x0c10.0.0.8 trap\n# a\u2028b\x85c\x1cd\n",  # one line each, for the C library too
        "",
    ],
)
def test_the_rest_of_the_file_stays_letter_for_letter(text):
    assert hosts.edited(text, [("10.0.0.9", "cam")], []) == text + "10.0.0.9\tcam\n"


@scenario
async def test_an_entry_of_his_for_this_pc_can_be_removed_again(lab, file):
    """He may point a name at the PC itself. Only what the system looks for stays."""
    file.write_text(HOSTS + "127.0.0.1\tapp.test\n")
    async with lab() as it:
        put = []
        it.core.runner.restore = lambda path, b64, mode: put.append(base64.b64decode(b64).decode())
        await it.verb("net.hosts.set", {"remove": ["127.0.0.1 app.test"]})
        await made(it)
        assert put == [HOSTS]


@pytest.mark.parametrize("name", ["Werkstatt", "werkstatt.lan", "localhost.localdomain", "LOCALHOST", "ip6-localhost"])
def test_what_the_pc_calls_itself_stays(monkeypatch, name):
    monkeypatch.setattr(hosts.os, "uname", lambda: type("Name", (), {"nodename": "werkstatt"}))
    with pytest.raises(hosts.VpcError) as error:
        hosts.edited(f"127.0.0.1 {name}\n", [], [("127.0.0.1", name)])
    assert error.value.code == "refused"


@scenario
async def test_what_another_program_wrote_meanwhile_stays(lab, file):
    async with lab() as it:
        put = []
        it.core.runner.restore = lambda path, b64, mode: put.append(base64.b64decode(b64).decode())
        await it.verb("net.hosts.set", {"add": ["10.0.0.9 cam"]})
        file.write_text(HOSTS + "10.0.0.8 new\n")
        await made(it)
        assert put == [HOSTS + "10.0.0.8 new\n10.0.0.9\tcam\n"]
