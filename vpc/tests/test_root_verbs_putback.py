"""putback.py, the last step of a way back: it looks first, does only what is missing, and may run twice."""

import os
import subprocess
import sys

import pytest

from vpc.root.verbs import nm, nmcli, putback
from vpc.tests.data.root_verbs.network import CABLE, CAFE, HOME, OVPN, WG, ports, profiles


class Pc:
    """nmcli with a state: `script` are the answers of the list of ports, one after the other, the last for ever."""

    def __init__(self, *script, saved=None):
        self.script, self.saved, self.did, self.waited = list(script), saved or profiles(), [], 0

    def __call__(self, argv, timeout=60):
        if argv == nmcli.PORTS:
            out = (self.script.pop(0) if len(self.script) > 1 else self.script[0])["out"]
            return 0, out, ""
        if argv == nmcli.PROFILES:
            return 0, self.saved["out"], ""
        self.did.append(argv)
        return 0, "", ""

    def sleep(self, seconds):
        self.waited += seconds


UP = ["nmcli", "-w", "14", "connection", "up", "uuid", HOME, "ifname", "wlp13s0"]


def test_the_checkpoint_has_done_it():
    pc = Pc(ports())
    putback.port(pc, "wlp13s0", HOME, pc.sleep)
    assert pc.did == [] and pc.waited == 0


def test_it_is_on_its_way():
    pc = Pc(ports(f"connecting (getting IP configuration):{HOME}"), ports(f"connecting (configuring):{HOME}"), ports())
    putback.port(pc, "wlp13s0", HOME, pc.sleep)
    assert pc.did == [] and pc.waited == 1


@pytest.mark.parametrize("state", [f"connected:{CAFE}", "disconnected:", f"connecting (configuring):{CAFE}"])
def test_another_one_or_none_is_there(state):
    pc = Pc(ports(state))
    putback.port(pc, "wlp13s0", HOME, pc.sleep)
    assert pc.did == [UP]


def test_it_does_not_get_up_by_itself():
    pc = Pc(ports(f"connecting (configuring):{HOME}"))
    putback.port(pc, "wlp13s0", HOME, pc.sleep)
    assert pc.did == [UP] and pc.waited == putback.SETTLE - 1


def test_a_port_that_was_free():
    pc = Pc(ports(cable=f"connected:{CABLE}"))
    putback.port(pc, "enp12s0", "-", pc.sleep)
    assert pc.did == [["nmcli", "-w", "15", "device", "disconnect", "enp12s0"]]
    pc = Pc(ports(cable="disconnected:"))
    putback.port(pc, "enp12s0", "-", pc.sleep)
    putback.port(pc, "gone0", "-", pc.sleep)
    assert pc.did == []


def test_old_settings_on_a_connection_that_runs_and_on_one_that_broke_down():
    reapply = ["nmcli", "device", "reapply", "wlp13s0"]
    pc = Pc(ports(f"connecting (configuring):{HOME}"), ports())
    putback.again(pc, "wlp13s0", HOME, pc.sleep)
    assert pc.did == [reapply]
    did = []

    def broken(argv, timeout=60):
        did.append(argv)
        return (4, "", "Error: not active\n") if argv == reapply else (0, "", "")

    putback.again(broken, "wlp13s0", HOME)
    assert did == [reapply, UP]


def test_the_radio():
    on = ["nmcli", "radio", "wifi", "on"]
    pc = Pc(ports("unavailable:"), ports("disconnected:"), ports(f"connecting (prepare):{HOME}"), ports())
    putback.radio(pc, HOME, pc.sleep)
    assert pc.did == [on] and pc.waited == 3
    pc = Pc(ports("disconnected:"))
    putback.radio(pc, HOME, pc.sleep)
    assert pc.did == [on, ["nmcli", "-w", "12", "connection", "up", "uuid", HOME]]
    pc = Pc(ports("disconnected:"))
    putback.radio(pc, "-", pc.sleep)
    assert pc.did == [on] and pc.waited == 0


@pytest.mark.parametrize(
    "active, wanted, does", [("wg0", "down", True), ("", "down", False), ("wg0", "up", False), ("", "up", True)]
)
def test_a_vpn(active, wanted, does):
    pc = Pc(ports(), saved=profiles(wg=active))
    putback.vpn(pc, WG, wanted)
    assert pc.did == ([["nmcli", "-w", "20", "connection", wanted, "uuid", WG]] if does else [])


def test_a_vpn_that_is_deleted_is_down():
    pc = Pc(ports())
    putback.vpn(pc, "00000000-0000-4000-8000-000000000000", "down")
    assert pc.did == []


def test_what_was_only_tried_goes(tmp_path, monkeypatch):
    monkeypatch.setattr(putback, "MEMORY", str(tmp_path))
    monkeypatch.setattr(putback, "CERTS", str(tmp_path))
    kept = {"office2-ca.pem", f"vpc-{HOME}.nmconnection", "other-ca.pem"}
    for name in {"office-ca.pem", "office-key.pem", f"vpc-{CAFE}.nmconnection"} | kept:
        (tmp_path / name).touch()
    pc = Pc(ports())
    putback.gone(pc, CAFE)
    putback.gone(pc, "office")
    putback.gone(pc, "docker0")  # a name counts only for a VPN
    assert pc.did == [["nmcli", "connection", "delete", "uuid", uuid] for uuid in (CAFE, OVPN)]
    assert {path.name for path in tmp_path.iterdir()} == kept
    putback.gone(pc, "never-there")


def test_the_keys_of_another_vpn_stay(tmp_path, monkeypatch):
    """The way back of a tried `office` must not take the keys of `office-2`, which he uses. The tags are those of the
    files that NetworkManager's OpenVPN plugin of girni really wrote when it was given each of them."""
    monkeypatch.setattr(putback, "CERTS", str(tmp_path))
    monkeypatch.setattr(putback, "MEMORY", str(tmp_path / "none"))
    tags = "ca cert key pkcs12 tls-auth tls-crypt tls-crypt-v2 extra-certs crl-verify".split()
    others = {"office-2-ca.pem", "office-home-tls-crypt.pem", "office-ca-key.pem", "office-notes.pem"}
    for name in {f"office-{tag}.pem" for tag in tags} | others:
        (tmp_path / name).touch()
    assert len(putback.certificates("office")) == len(tags)
    putback.gone(Pc(ports()), "office")
    assert {path.name for path in tmp_path.iterdir()} == others
    assert [os.path.basename(path) for path in putback.certificates("office-2")] == ["office-2-ca.pem"]


def test_no_name_reaches_beyond_its_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(putback, "CERTS", str(tmp_path / "certs"))
    (tmp_path / "certs").mkdir()
    (tmp_path / "x-key.pem").touch()
    assert putback.certificates("../x") == [] and putback.certificates("*") == []


def test_a_failure_is_one_line():
    def run(argv, timeout=60):
        return 8, "", "Error: NetworkManager is not running.\n"

    with pytest.raises(putback.Failed, match="^Error: NetworkManager is not running.$"):
        putback.port(run, "wlp13s0", HOME)


def test_a_failure_says_why_and_not_the_hint():
    said = "Error: Connection activation failed.\nHint: use 'journalctl -xe' to get more details.\n"
    with pytest.raises(putback.Failed, match="^Error: Connection activation failed.$"):
        putback.port(lambda argv, timeout=60: (4, "", said), "wlp13s0", HOME)


def test_as_the_program_that_the_timer_starts(lab_folder):
    """The exact command of the undo, as its own process, in test mode: nothing on this PC moves."""
    argv = nm.back("radio", "-")
    assert argv[:3] == ["/usr/bin/python3", "-I", "-B"] and os.path.isfile(argv[3])
    env = {"VPC_TEST": "1", "VPC_ROOT_CONFIG": str(lab_folder / "root.json"), "PATH": "/usr/bin"}
    done = subprocess.run([sys.executable, *argv[1:]], env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert (lab_folder / "state" / "exec.log").read_text() == '{"argv": ["nmcli", "radio", "wifi", "on"]}\n'
    bad = subprocess.run([sys.executable, *nm.back("nothing")[1:]], env=env, capture_output=True, text=True)
    assert bad.returncode != 0


@pytest.fixture
def lab_folder(tmp_path):
    from vpc.tests.fixtures.rootlab import Lab

    made = Lab(tmp_path)
    (tmp_path / "state").mkdir()
    return made.folder


def test_a_character_that_splitlines_takes_for_a_break_cuts_nothing():
    name = "Cafe\u2028Bar"
    assert nmcli.profiles(f"u1:wifi:yes:wlo1:no:{name}\n")["u1"].name == name
    assert nmcli.ports(f"wlo1:wifi:{name}:u1\n")["wlo1"].state == name
    assert nmcli.values(f"connection.id:{name}\nb:1\n") == {"connection.id": name, "b": "1"}


def test_a_default_route_over_several_ways_names_them_all():
    text = '[{"dst": "default", "nexthops": [{"dev": "wlo1"}, {"dev": "enp5s0"}]}, {"dst": "default", "dev": "eth0"}]'
    assert nmcli.routed(text) == {"wlo1", "enp5s0", "eth0"}


def test_what_nmcli_escapes():
    assert nmcli.fields(r"a\:b:c\\:d") == ["a:b", "c\\", "d"]
    assert nmcli.fields("") == [""] and nmcli.fields("::") == ["", "", ""] and nmcli.fields("x\\") == ["x"]
    found = nmcli.profiles(profiles()["out"])
    assert found[HOME].name == "Home: 5\\G" and found[HOME].active and not found[CAFE].active
    assert nmcli.values("a:1\nb:x:y\na:2\n") == {"a": "1", "b": "x:y"}
    assert nmcli.routed("[]") == nmcli.routed("rubbish") == nmcli.routed("") == set()
