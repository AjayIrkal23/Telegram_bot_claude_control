"""`pkg.simulate` and the topic `updates`, with apt, snapd and fwupd that only answer. The apt lines are cut from what
apt 3.2 on mercy printed on 23 December."""
import asyncio
import json

import pytest

from vpc.agent.system import packages, updates
from vpc.common.protocol import VpcError
from vpc.tests.data.system.fakes import FakeCtx

OPTS = ["-o", "Dpkg::Options::=--force-confdef", "-o", "Dpkg::Options::=--force-confold",
        "-o", "DPkg::Lock::Timeout=60"]
SIM = ["apt-get", "-s", "-o", "Debug::NoLocking=1", *OPTS]
HEAD = "Reading package lists...\nBuilding dependency tree...\nSolving dependencies...\n"
UPGRADE = HEAD + """2 upgraded, 1 newly installed, 0 to remove and 0 not upgraded.
Inst libc6 [2.39-0ubuntu8.3] (2.39-0ubuntu8.4 Ubuntu:24.04/noble-updates, Ubuntu:24.04/noble-security [amd64]) []
Inst htop [3.4.0] (3.4.1 Ubuntu:24.04/noble-updates [amd64])
Inst linux-image-new (6.8.1 Ubuntu:24.04/noble-updates [amd64])
Conf libc6 (2.39-0ubuntu8.4 Ubuntu:24.04/noble-updates [amd64])
"""
REMOVE_NM = HEAD + """0 upgraded, 0 newly installed, 2 to remove and 147 not upgraded.
Remv nm-connection-editor [1.36.0-4ubuntu1]
Remv network-manager [1.54.3-2ubuntu3.2] [network-manager-openvpn:amd64 ]
"""
REMOVE_PYTHON = (" yq : Depends: python3:any\nE: Unable to satisfy dependencies. Reached two conflicting "
                 "assignments:\n   1. shim-signed:amd64 is selected for install\n")


def ctx_for(out="", rc=0, err="", pc="mercy"):
    return FakeCtx(pc, runs=[(["apt-cache", "pkgnames"], "htop\nnetwork-manager\ncowsay\npython3\nlibstdc++6\n"),
                             (SIM, rc, out, err)])


def test_the_line_of_the_sheet_is_the_line_of_contract_10_3_with_a_dry_run():
    assert packages.simulate_argv("upgrade", []) == [*SIM, "dist-upgrade"]
    assert packages.simulate_argv("upgrade", ["htop"]) == [*SIM, "install", "--only-upgrade", "--", "htop"]
    assert packages.simulate_argv("install", ["cowsay"]) == [*SIM, "install", "--", "cowsay"]
    assert packages.simulate_argv("remove", ["htop"]) == [*SIM, "remove", "--", "htop"]


def simulate(ctx, **args):
    return asyncio.run(packages.simulate(ctx, args))


def test_pkg_simulate_says_what_is_installed_upgraded_and_removed():
    ctx = ctx_for(UPGRADE)
    assert simulate(ctx, op="upgrade") == {"install": ["linux-image-new"], "remove": [], "upgrade": ["libc6", "htop"]}
    assert ctx.ran == [[*SIM, "dist-upgrade"]] and ctx.envs[-1]["LC_ALL"] == "C" and ctx.envs[-1]["PATH"]


def test_one_that_would_remove_network_manager_is_refused():
    data = simulate(ctx_for(REMOVE_NM), op="remove", names=["network-manager"])
    assert data["remove"] == ["nm-connection-editor", "network-manager"]
    assert data["refused"] == "This app and the way to mercy need network-manager."


def test_an_apt_that_ends_with_100_and_names_nothing_gives_its_message():
    data = simulate(ctx_for(REMOVE_PYTHON, rc=100), op="remove", names=["python3"])
    assert data["remove"] == [] and data["refused"].startswith("apt does not do that: Unable to satisfy dependencies")


def test_a_count_that_does_not_fit_the_lines_is_refused():
    broken = HEAD + "0 upgraded, 0 newly installed, 3 to remove and 0 not upgraded.\nRemv htop [1]\n"
    assert "refused" in simulate(ctx_for(broken), op="remove", names=["htop"])
    assert "refused" in simulate(ctx_for("garbage"), op="remove", names=["htop"])


@pytest.mark.parametrize("args", [
    {"op": "install"}, {"op": "remove", "names": []}, {"op": "upgrade", "names": []},
    {"op": "install", "names": ["htop-"]}, {"op": "install", "names": ["--reinstall"]},
    {"op": "install", "names": ["./evil.deb"]}, {"op": "install", "names": ["python3.1"]}])
def test_only_names_that_apt_knows_reach_it(args):
    ctx = ctx_for(UPGRADE)
    with pytest.raises(VpcError) as error:
        asyncio.run(packages.simulate(ctx, args))
    assert error.value.code == "bad_args"
    assert all(argv[0] == "apt-cache" for argv in ctx.ran)


def test_a_name_with_plus_signs_is_taken_as_apt_knows_it():
    assert "refused" not in simulate(ctx_for(HEAD + "0 upgraded, 0 newly installed, 0 to remove and 0 not upgraded.\n"),
                                     op="install", names=["libstdc++6"])


# updates

FWUPD = json.dumps({"Devices": [{"Name": "UEFI dbx", "DeviceId": "362301da", "Version": "20230501",
                                 "Releases": [{"Version": "20260707"}, {"Version": "20250101"}]}]})


@pytest.fixture
def world(tmp_path, monkeypatch):
    stamp = tmp_path / "stamp"
    stamp.write_text("")
    lists = tmp_path / "lists"
    lists.mkdir()
    status = tmp_path / "status"
    status.write_text("")
    reboot = tmp_path / "reboot-required"
    monkeypatch.setattr(updates, "STAMP", str(stamp))
    monkeypatch.setattr(updates, "LISTS", str(lists))
    monkeypatch.setattr(updates, "STATUS", str(status))
    monkeypatch.setattr(updates.identity, "REBOOT", str(reboot))
    asked = []

    def snaps(path, url, timeout=10):
        asked.append(url)
        return {"result": [{"name": "firefox", "version": "160.0"}]}
    monkeypatch.setattr(updates.unixhttp, "get_json", snaps)
    updates.forget()
    return {"tmp": tmp_path, "status": status, "asked": asked, "reboot": reboot}


def updates_ctx(auto="1", firmware=(0, FWUPD)):
    return FakeCtx(runs=[
        ([*SIM, "dist-upgrade"], UPGRADE),
        (["apt-config", "dump"], f'APT::Periodic::Unattended-Upgrade "{auto}";\n'),
        (["fwupdmgr", "get-updates", "--json"], firmware[0], firmware[1], "")])


def test_updates_lists_apt_snap_and_firmware_with_security_marked(world):
    (world["reboot"]).write_text("")
    (world["tmp"] / "reboot-required.pkgs").write_text("dbus\nlibc6\n")
    data = asyncio.run(updates.read(updates_ctx(), {}))
    assert data["apt"] == [
        {"name": "libc6", "from": "2.39-0ubuntu8.3", "to": "2.39-0ubuntu8.4", "security": True},
        {"name": "htop", "from": "3.4.0", "to": "3.4.1", "security": False},
        {"name": "linux-image-new", "from": None, "to": "6.8.1", "security": False}]
    assert data["snap"] == [{"name": "firefox", "version": "160.0"}]
    assert data["firmware"] == [{"device": "362301da", "name": "UEFI dbx", "from": "20230501", "to": "20260707"}]
    assert data["auto"] is True and data["reboot_required"] == ["dbus", "libc6"] and data["listed_at"] > 0
    assert world["asked"] == ["/v2/find?select=refresh"]


def test_updates_are_kept_until_dpkg_changes_something(world):
    ctx = updates_ctx(auto="0")
    for _ in range(3):
        assert asyncio.run(updates.read(ctx, {}))["auto"] is False
    assert len(ctx.commands(*SIM)) == 1 and len(world["asked"]) == 1
    world["status"].write_text("something was installed")
    asyncio.run(updates.read(ctx, {}))
    assert len(ctx.commands(*SIM)) == 2


def test_a_source_that_fails_costs_its_own_list_only(world, monkeypatch):
    def broken(path, url, timeout=10):
        raise OSError("no snapd")
    monkeypatch.setattr(updates.unixhttp, "get_json", broken)
    data = asyncio.run(updates.read(updates_ctx(firmware=(2, "")), {}))
    assert data["snap"] == [] and data["firmware"] == [] and len(data["apt"]) == 3
