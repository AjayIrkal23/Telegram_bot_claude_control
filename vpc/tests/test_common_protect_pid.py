"""check_pid on a fake /proc, with girni's real titles (the kernel cuts them at 15 characters) and unit names."""
import json
import os
import socket
import threading
from pathlib import Path

import pytest

from vpc.common import pcs, protect


@pytest.fixture(autouse=True)
def the_list_of_the_tests(monkeypatch):
    """The two PCs of the tests, whatever the settings say of the PC that the tests run on."""
    monkeypatch.setattr(pcs, "_given", {"pcs": str(Path(__file__).resolve().parents[1] / "pcs.json")})


CVAT, MINE, PSQL = "c" * 64, "d" * 64, "e" * 64
BOXES = {CVAT: ("cvat_server", "cvat"), MINE: ("web", "mine"), PSQL: ("dva_onair_psql", "")}
USER = "/user.slice/user-1000.slice/user@1000.service"
TERMS = f"{USER}/app.slice/gnome-terminal-server.service"


def spawn(root, pid, ppid, cmdline, cgroup, exe=None):
    folder = root / str(pid)
    folder.mkdir()
    (folder / "cmdline").write_bytes(b"".join(a.encode() + b"\0" for a in cmdline))
    comm = os.path.basename(cmdline[0])[:15] if cmdline else "kworker"
    (folder / "stat").write_text(f"{pid} ({comm}) S {ppid} {pid} {pid} 0 -1 4194304 0\n")
    if cgroup is not None:
        (folder / "cgroup").write_text(f"0::{cgroup}\n")
    if exe:
        os.symlink(exe, folder / "exe")


@pytest.fixture
def proc(tmp_path):
    spawn(tmp_path, 1, 0, ["/sbin/init"], "/init.scope")
    spawn(tmp_path, 100, 1, ["/usr/lib/systemd/systemd", "--user"], f"{USER}/init.scope")
    spawn(tmp_path, 200, 100, ["/usr/libexec/gnome-terminal-server"], TERMS)
    for shell, program, pid in (("a", "DOCKET-Flask_Application-5001", 210),
                                ("b", "DOCKET-dataupload-sendviolationdata", 220), ("c", "top", 230)):
        spawn(tmp_path, pid, 200, ["bash"], f"{USER}/app.slice/vte-spawn-{shell}.scope")
        spawn(tmp_path, pid + 1, pid, [program], f"{USER}/app.slice/vte-spawn-{shell}.scope")
    spawn(tmp_path, 300, 1, ["postgres: cvat"], f"/system.slice/docker-{CVAT}.scope")
    spawn(tmp_path, 301, 1, ["nginx"], f"/system.slice/docker-{MINE}.scope")
    spawn(tmp_path, 302, 1, ["postgres"], f"/docker/{PSQL}")
    spawn(tmp_path, 400, 1, ["/opt/bot/.venv/bin/python", "bot.py"], "/system.slice/claude-rc-bot.service",
          exe="/usr/bin/python3.12")
    spawn(tmp_path, 401, 1, ["tmux", "-L", "claude-rc", "new-session"], "/system.slice/claude-rc-bot.service")
    spawn(tmp_path, 402, 401, ["claude", "remote-control"], "/system.slice/claude-rc-bot.service")
    spawn(tmp_path, 403, 402, ["python3", "bot.py"], "/system.slice/claude-rc-bot.service")   # a project's own bot
    spawn(tmp_path, 500, 100, ["/home/mercy/.local/share/vpc/venv/bin/python", "-m", "vpc.agent.main"],
          f"{USER}/app.slice/vpc-agent.service")
    spawn(tmp_path, 501, 100, ["/usr/bin/dbus-daemon", "--session"], f"{USER}/session.slice/dbus.service")
    # recorded on mercy: a sub-group of app.slice that is no unit, as Claude Code makes for its shells
    spawn(tmp_path, 502, 100, ["/usr/bin/zsh", "-c", "sleep 60"], f"{USER}/app.slice/claude-code-bash")
    # recorded on mercy: programs that D-Bus started sit in the cgroup of the user's bus
    bus = f"{USER}/session.slice/dbus.service"
    spawn(tmp_path, 503, 501, ["/usr/libexec/gnome-shell-calendar-server"], bus)
    spawn(tmp_path, 504, 501, ["/usr/bin/gjs", "-m", "/usr/share/gnome-shell/org.gnome.ScreenSaver"], bus)
    spawn(tmp_path, 505, 1, ["@dbus-daemon", "--system"], "/system.slice/dbus.service")      # exe unreadable
    spawn(tmp_path, 506, 501, [""], bus)                                                      # no name at all
    spawn(tmp_path, 600, 1, ["bash"], None)                                                   # cgroup unreadable
    spawn(tmp_path, 601, 1, ["x"], "/user.slice/x.scope", exe="/usr/bin/anydesk (deleted)")
    return str(tmp_path)


def verdict(proc, pid, pc, containers=lambda: BOXES):
    found = protect.check_pid(pid, pc, proc=proc, containers=containers)
    return found and found[0]


@pytest.mark.parametrize("pid", [210, 211, 220, 221])
def test_the_licence_app_the_uploader_and_the_shells_above_them(proc, pid):
    assert verdict(proc, pid, "girni") == "danger"
    assert verdict(proc, pid, "mercy") is None


def test_the_terminal_server_above_them_and_another_program_in_a_window(proc):
    assert verdict(proc, 200, "girni") == "danger"
    assert verdict(proc, 230, "girni") is None and verdict(proc, 231, "girni") is None
    assert "nothing starts them again" in protect.check_pid(210, "girni", proc=proc, containers=dict)[1]


def test_pid_1_the_user_manager_and_the_session_bus(proc):
    for pid in (1, 100, 501):
        assert verdict(proc, pid, "mercy") == "refuse", pid


def test_pid_1_and_the_user_manager_count_by_themselves_too(tmp_path):
    spawn(tmp_path, 1, 0, ["/sbin/init"], "/init.scope")                # nothing protected runs below it here
    assert "Turn off Docketrun Assist" in protect.check_pid(1, "mercy", proc=str(tmp_path))[1]
    spawn(tmp_path, 100, 1, ["/usr/lib/systemd/systemd", "--user"], f"{USER}/init.scope")
    assert verdict(str(tmp_path), 100, "mercy") == "refuse"


def test_a_program_in_a_sub_group_that_is_no_unit_is_an_ordinary_one(proc):
    assert verdict(proc, 502, "mercy") is None and verdict(proc, 502, "girni") is None


def test_what_d_bus_merely_started_can_be_ended_and_the_bus_itself_cannot(proc):
    for pid in (503, 504):
        assert verdict(proc, pid, "mercy") is None and verdict(proc, pid, "girni") is None, pid
    for pid in (501, 505, 506):
        assert verdict(proc, pid, "mercy") == "refuse", pid


def test_containers(proc):
    assert protect.check_pid(300, "girni", proc=proc, containers=lambda: BOXES) == (
        "danger", "CVAT stops; its containers are removed.")
    assert verdict(proc, 302, "girni") == "danger"
    assert verdict(proc, 301, "girni") is None
    assert verdict(proc, 300, "mercy") is None


def silent():
    raise OSError("docker does not answer")


def test_when_docker_is_silent_or_does_not_know_the_container(proc):
    for containers in (silent, dict):
        assert protect.check_pid(301, "girni", proc=proc, containers=containers) == (
            "danger", "A program in a container ends.")
        assert verdict(proc, 301, "mercy", containers) is None


def test_of_the_bot_only_the_main_process_counts(proc):
    assert verdict(proc, 400, "mercy") == "refuse"
    for pid in (401, 402, 403):
        assert verdict(proc, pid, "mercy") is None, pid
    assert verdict(proc, 500, "mercy") == "refuse"


def test_what_cannot_be_read_is_strict_and_a_gone_process_is_nothing(proc):
    assert verdict(proc, 600, "mercy") == "danger"
    assert verdict(proc, 999, "girni") is None
    assert verdict(proc, 601, "girni") == "danger"          # by its program file, also once that was replaced


def test_many_pids_in_one_look(proc):
    asked = []
    found = protect.check_pids([200, 230, 300, 301, 401], "girni", proc=proc,
                               containers=lambda: asked.append(1) or BOXES)
    assert {pid: level for pid, (level, _) in found.items()} == {200: "danger", 300: "danger"}
    assert len(asked) == 1                                  # Docker is asked once


def test_the_real_proc_of_this_machine_is_readable():
    assert protect.check_pid(1, "mercy")[0] == "refuse"
    assert protect.check_pid(os.getpid(), "mercy", containers=dict) is None


def test_docker_names_reads_the_socket(tmp_path):
    path = str(tmp_path / "docker.sock")
    server = socket.socket(socket.AF_UNIX)
    server.bind(path)
    server.listen(1)
    body = json.dumps([{"Id": CVAT, "Names": ["/cvat_server"], "Labels": {"com.docker.compose.project": "cvat"}},
                       {"Id": MINE, "Names": ["/web"], "Labels": None}]).encode()
    seen = []

    def serve():
        conn = server.accept()[0]
        seen.append(conn.recv(4096))
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n%s" % (len(body), body))
        conn.close()

    threading.Thread(target=serve, daemon=True).start()
    running = tmp_path / "docker.pid"
    with pytest.raises(OSError):                # systemd listens there while Docker is off, and a look would start it
        protect.docker_names(path, str(running))
    assert seen == []
    running.write_text("1")
    assert protect.docker_names(path, str(running)) == {CVAT: ("cvat_server", "cvat"), MINE: ("web", "")}
    assert seen[0].startswith(b"GET /containers/json HTTP/1.1")
    server.close()
    with pytest.raises(OSError):
        protect.docker_names(str(tmp_path / "none.sock"), str(running))
