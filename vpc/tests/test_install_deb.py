"""The scripts of the .deb (contracts 28.1), run as dpkg runs them, against a made-up PC in a folder of the test."""
import fcntl
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

VPC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(VPC.parent))

from vpc.install import calls_vpc, debfile, rootpart  # noqa: E402

BUILD = "2027-01-02.3"
VERSION = "2027.01.02.3"
SCRIPTS = ("preinst", "postinst", "prerm", "postrm")


@pytest.fixture(scope="module")
def package(tmp_path_factory):
    """The .deb of a release without any program in it, and its control folder."""
    top = tmp_path_factory.mktemp("deb")
    source = top / "source"
    source.mkdir()
    (source / "release.json").write_text(json.dumps({"build": BUILD}))
    (source / "deb").mkdir()
    for one in (VPC / "deb").iterdir():
        (source / "deb" / one.name).write_bytes(one.read_bytes())
    deb = debfile.build(source, top / "x.deb")
    subprocess.run(["dpkg-deb", "-e", str(deb), str(top / "control")], check=True)
    return deb, top / "control"


class Pc:
    """The four scripts with every path moved below `top`, and stand-ins that note what was asked of them."""

    def __init__(self, control: Path, top: Path):
        self.top, self.home = top, top / "home/u"
        for folder in ("bin", "etc/vpc", "var/lib/vpc-setup", "run", "home/u"):
            (top / folder).mkdir(parents=True, exist_ok=True)
        self.cgroup = top / "cgroup"
        self.cgroup.write_text("0::/user.slice/session-2.scope\n")
        end = lambda name: f"exit $(cat {top}/{name} 2>/dev/null || echo 0)"  # noqa: E731
        self._stand_in("systemd-run", f'echo "$*" >> {top}/systemd-run.log; {end("systemd-fails")}')
        self._stand_in("python3", f'echo "$*" >> {top}/python.log; cat >> {top}/python.in; {end("python-fails")}')
        self._stand_in("chattr", "exit 0")
        moved = [("/etc/vpc/", f"{top}/etc/vpc/"), ("/var/", f"{top}/var/"), ("/usr/lib/", f"{top}/usr/lib/"),
                 ("/run/vpc-setup.lock", f"{top}/run/vpc-setup.lock"), ("/proc/self/cgroup", str(self.cgroup)),
                 ("/usr/bin/python3", f"{top}/bin/python3"), ("flock -w 120", "flock -w 1")]
        for name in SCRIPTS:
            text = (control / name).read_text()
            for place, there in moved:
                text = text.replace(place, there)
            (top / name).write_text(text)

    def _stand_in(self, name: str, body: str) -> None:
        (self.top / "bin" / name).write_text(f"#!/bin/sh\n{body}\n")
        (self.top / "bin" / name).chmod(0o755)

    def set_up(self, **found) -> None:
        (self.top / "etc/vpc/setup.json").write_text(json.dumps({"user": "u", "build": BUILD, "state": "done"} | found))

    def script(self, name: str, *args: str, **env: str) -> subprocess.CompletedProcess:
        return subprocess.run(["sh", str(self.top / name), *args], capture_output=True, text=True, timeout=60,
                              env={"PATH": f"{self.top}/bin:/usr/bin:/bin"} | env)

    def asked(self, log: str) -> str:
        path = self.top / log
        return path.read_text() if path.is_file() else ""


@pytest.fixture
def pc(package, tmp_path):
    return Pc(package[1], tmp_path)


def test_every_script_is_shell_and_has_its_places_filled_in(package):
    control = package[1]
    for name in SCRIPTS:
        subprocess.run(["sh", "-n", str(control / name)], check=True)
        assert "@" not in (control / name).read_text().replace("$@", ""), name
        assert (control / name).stat().st_mode & 0o111, name
        # -I -B: no module of the folder he stands in, and nothing written below /usr
        assert all("/usr/bin/python3 -I -B " in line for line in (control / name).read_text().splitlines()
                   if "/usr/bin/python3" in line), name
    field = lambda key: subprocess.run(["dpkg-deb", "-f", str(package[0]), key], capture_output=True,  # noqa: E731
                                       text=True, check=True).stdout.strip()
    assert (field("Package"), field("Version"), field("Architecture")) == ("docketrun-assist", VERSION, "amd64")
    assert int(field("Installed-Size")) >= 1


def test_the_command_and_the_menu_entry_start_the_setup_of_the_package(package, tmp_path):
    subprocess.run(["dpkg-deb", "-x", str(package[0]), str(tmp_path)], check=True)
    command = tmp_path / "usr/bin/docketrun-assist-setup"
    assert "exec /usr/bin/python3 -I -B /usr/lib/docketrun-assist/install/main.py \"$@\"" in command.read_text()
    assert command.stat().st_mode & 0o111
    entry = (tmp_path / "usr/share/applications/docketrun-assist-setup.desktop").read_text()
    assert "Exec=docketrun-assist-setup\n" in entry and "Icon=docketrun-assist\n" in entry
    icon = tmp_path / "usr/share/icons/hicolor/scalable/apps/docketrun-assist.svg"
    assert icon.read_bytes() == (VPC / "web/public/icons/icon.svg").read_bytes()


def test_postinst_on_a_pc_without_a_setup_changes_nothing_and_says_one_line(pc):
    done = pc.script("postinst", "configure", "")
    assert done.returncode == 0 and done.stdout.count("\n") == 1 and "docketrun-assist-setup" in done.stdout
    assert pc.asked("systemd-run.log") == "" and pc.asked("python.log") == ""


@pytest.mark.parametrize("found, updates", [
    ({"build": "2026-12-30.1"}, True),                       # an older build is set up: the update starts by itself
    ({"build": BUILD}, False),                               # this one already
    ({"build": "2026-12-30.1", "state": "running"}, False),  # a setup that never finished is his to finish
])
def test_postinst_updates_a_finished_setup_of_another_build(pc, found, updates):
    pc.set_up(**found)
    assert pc.script("postinst", "configure", "old").returncode == 0
    asked = pc.asked("systemd-run.log")
    if updates:
        assert "--unit=vpc-setup-update" in asked and asked.rstrip().endswith("install/main.py --update")
    else:
        assert asked == ""


def test_postinst_ends_with_0_also_when_the_update_cannot_start(pc):
    pc.set_up(build="2026-12-30.1")
    (pc.top / "systemd-fails").write_text("1")
    done = pc.script("postinst", "configure", "old")
    assert done.returncode == 0 and "run docketrun-assist-setup" in done.stdout
    (pc.top / "etc/vpc/setup.json").write_text("not json")
    assert pc.script("postinst", "configure", "old").returncode == 0
    assert pc.script("postinst", "abort-upgrade").returncode == 0


@pytest.mark.parametrize("have, refused", [("2027-01-02.4", True), ("2027-02-01.1", True), (BUILD, False),
                                           ("2026-12-30.1", False)])
def test_preinst_refuses_a_build_that_is_older_than_the_one_set_up(pc, have, refused):
    pc.set_up(build=have)
    for word in ("install", "upgrade"):
        done = pc.script("preinst", word, "old")
        assert done.returncode == (1 if refused else 0), (word, done.stderr)
        assert ("vpc setup --back" in done.stderr) == refused


def test_preinst_asks_nothing_where_nothing_is_set_up(pc):
    assert pc.script("preinst", "install").returncode == 0
    pc.set_up(build="2030-01-01.1")
    assert pc.script("preinst", "abort-upgrade", "x").returncode == 0


@pytest.mark.parametrize("args, env", [(("upgrade", "new"), {}), (("deconfigure",), {}),
                                       (("remove",), {"DOCKETRUN_ASSIST_REMOVING": "1"})])
def test_prerm_of_an_update_or_of_the_removals_own_apt_removes_nothing(pc, args, env):
    pc.set_up()
    assert pc.script("prerm", *args, **env).returncode == 0
    assert pc.asked("python.log") == ""


def test_prerm_without_a_setup_lets_the_package_go(pc):
    assert pc.script("prerm", "remove").returncode == 0
    assert pc.asked("python.log") == ""


def test_prerm_removes_the_setup_first_in_the_foreground(pc):
    pc.set_up()
    done = pc.script("prerm", "remove")
    assert done.returncode == 0, done.stderr
    assert pc.asked("python.log").rstrip().endswith("docketrun-assist/install/rootpart.py")
    line = pc.asked("python.in")
    msg = rootpart.parse(line)                              # what the root part takes, not only what the script writes
    assert msg == {"kind": "remove", "user": "u", "answers": {"from_apt": True}, "staging": False, "purge": False,
                   "foreground": True}


def test_prerm_keeps_the_package_when_the_removal_did_not_finish(pc):
    pc.set_up()
    (pc.top / "python-fails").write_text("1")
    assert pc.script("prerm", "remove").returncode != 0


def test_prerm_waits_for_a_setup_that_runs_and_then_gives_up(pc):
    pc.set_up()
    with open(pc.top / "run/vpc-setup.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)                        # as a setup that runs holds it
        done = pc.script("prerm", "remove")
    assert done.returncode == 1 and "Another setup is running" in done.stderr and pc.asked("python.log") == ""


@pytest.mark.parametrize("inside", ["cgroup", "tmux"])
def test_prerm_refuses_in_a_root_terminal_of_the_app_which_would_end_with_it(pc, inside):
    pc.set_up()
    env = {}
    if inside == "cgroup":
        pc.cgroup.write_text("0::/system.slice/vpcterm-3.scope\n")
    else:
        env["TMUX"] = "/run/vpc/term.sock,12,0"
    done = pc.script("prerm", "remove", **env)
    assert done.returncode == 1 and "ssh" in done.stderr and pc.asked("python.log") == ""


def _purge_list(pc: Pc, caa: bool) -> None:
    """purge.json as a removal writes it, with its folders moved below the made-up PC."""
    (pc.top / "etc/vpc/page.json").write_text(json.dumps({"caa": caa}))
    ctx = SimpleNamespace(root=pc.top, home="/home/u", path=lambda p: pc.top / p.lstrip("/"))
    calls_vpc.kept(ctx, {})
    listed = pc.top / "var/lib/vpc-setup/purge.json"
    listed.write_text(listed.read_text().replace('"/', f'"{pc.top}/').replace('"keep:/', f'"keep:{pc.top}/'))


def _fill(pc: Pc) -> dict:
    ours = ["var/lib/vpc", "var/log/vpc", "home/u/.local/state/vpc", "home/u/.local/state/claude-rc-bot"]
    theirs = ["home/u/Documents", "home/u/.config", "var/lib/other"]
    for one in ours + theirs + ["home/u/.local/state/vpc/certs"]:
        (pc.top / one).mkdir(parents=True, exist_ok=True)
        (pc.top / one / "file").write_text(one)
    return {"ours": ours, "theirs": theirs}


@pytest.mark.parametrize("caa", [True, False])
def test_purge_deletes_what_a_removal_kept_and_nothing_else(pc, caa):
    folders = _fill(pc)
    _purge_list(pc, caa)
    listed = pc.top / "var/lib/vpc-setup/purge.json"
    wrong = [f"{pc.top}/home/u", f"{pc.top}/var/lib/other", f"{pc.top}/var/lib/vpc/../other",
             f"keep:{pc.top}/home/u/Documents"]
    listed.write_text(listed.read_text().replace("[\n", "[\n" + "".join(f"{json.dumps(one)},\n" for one in wrong)))
    assert pc.script("postrm", "purge").returncode == 0
    for one in folders["ours"] + ["var/lib/vpc-setup"]:
        assert not (pc.top / one).exists(), one
    for one in folders["theirs"]:
        assert (pc.top / one / "file").read_text() == one
    # the certificates stay only when a CAA entry of his DNS names their account
    assert (pc.home / "docketrun-assist-acme/file").is_file() == caa


def test_postrm_does_nothing_but_at_a_purge_with_a_list(pc):
    folders = _fill(pc)
    assert pc.script("postrm", "purge").returncode == 0             # no list: nothing was set up and removed
    _purge_list(pc, False)
    for word in ("remove", "upgrade"):
        assert pc.script("postrm", word).returncode == 0
    for one in folders["ours"]:
        assert (pc.top / one / "file").is_file()
