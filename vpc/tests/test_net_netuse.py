"""What each program and container uses (the topic `netuse`): sockets, programs, containers and ports are fakes of the
test; the reader of the kernel and the look-up of programs have their own tests in test_net_sockets.py."""
import asyncio
import ipaddress
import os

import pytest
from vpc.agent.network import counters, netuse, owners
from vpc.common.protocol import VpcError
from vpc.tests.data.net_dev import recorded as R
from vpc.tests.data.net_dev.fakes import FakeCtx

HOST_SCOPE = "/system.slice/docker-" + "a" * 64 + ".scope"       # a container on the host's network
TERMINAL = "/user.slice/app.slice/terminal.scope"
PROGRAMS = {101: "claude", 102: "mongod", 103: "nginx", 104: "docker-proxy", 105: "resolver", 109: "curl"}


def held(tmp_path, monkeypatch):
    """Fake /sys/fs/cgroup and /proc: one program for each socket of `PROGRAMS`, all in the group of a terminal."""
    root, proc = tmp_path / "groups", tmp_path / "programs"
    for group in (TERMINAL, HOST_SCOPE):
        (root / group.strip("/")).mkdir(parents=True)
        (root / group.strip("/") / "cgroup.procs").write_text("" if group == HOST_SCOPE else
                                                              "".join(f"{inode}\n" for inode in PROGRAMS))
    for inode, name in PROGRAMS.items():
        (proc / str(inode) / "fd").mkdir(parents=True)
        (proc / str(inode) / "comm").write_text(name + "\n")
        (proc / str(inode) / "fd" / "3").symlink_to(f"socket:[{inode}]")
    monkeypatch.setattr(owners, "CGROUP", str(root))
    monkeypatch.setattr(owners, "PROC", str(proc))
    return {group: os.stat(root / group.strip("/")).st_ino for group in (TERMINAL, HOST_SCOPE)}


def sock(ids, sk, peer, sent, received, inode=0, group=TERMINAL):
    return {"sk": sk, "peer": ipaddress.ip_address(peer), "sent": sent, "received": received, "inode": inode,
            "group": ids[group]}


def every(ids, sent, received):
    return [sock(ids, "s1", "140.82.112.3", sent, received, 101),
            sock(ids, "s2", "127.0.0.1", sent, received, 102),                   # this PC itself
            sock(ids, "s3", "192.168.29.12", sent, received, 103),               # its own address
            sock(ids, "s4", "172.17.0.5", sent, received, 104),                  # a Docker network
            sock(ids, "s7", "127.0.0.53", sent, received, 105),                  # any loopback address
            sock(ids, "s6", "151.101.1.1", sent, received, 106, HOST_SCOPE)]


def world(tmp_path, monkeypatch, docker):
    """Two containers: `web` on a bridge, `host` on the host's network."""
    sys_net = tmp_path / "net"
    (sys_net / "wlp" / "device").mkdir(parents=True)
    (sys_net / "wlp" / "statistics").mkdir()
    monkeypatch.setattr(counters, "NET", str(sys_net))
    monkeypatch.setattr(netuse, "_docker", lambda: docker)
    cgroup, proc = tmp_path / "cg", tmp_path / "proc"
    for ident, pid in (("b" * 64, 7), ("a" * 64, 8)):
        (cgroup / f"docker-{ident}.scope").mkdir(parents=True)
        (cgroup / f"docker-{ident}.scope" / "cgroup.procs").write_text(f"{pid}\n")
        (proc / str(pid) / "net").mkdir(parents=True)
    monkeypatch.setattr(netuse, "CGROUP", str(cgroup))
    monkeypatch.setattr(netuse, "PROC", str(proc))
    return sys_net / "wlp" / "statistics", proc


def dev(proc, pid, rx, tx):
    (proc / str(pid) / "net" / "dev").write_text(
        "Inter-|  Receive\n face |bytes\n"
        f"    lo: 999999999 1 0 0 0 0 0 0 999999999 1 0 0 0 0 0 0\n"
        f"  eth0: {rx} 1 0 0 0 0 0 0 {tx} 1 0 0 0 0 0 0\n")


DOCKER = [("b" * 64, "web", "bridge"), ("a" * 64, "host-one", "host")]


def measure(tmp_path, monkeypatch, docker=DOCKER, seconds=2.0, new=None, port_later=(21000, 9000)):
    stats, proc = world(tmp_path, monkeypatch, docker)
    ids = held(tmp_path, monkeypatch)
    now, listed = [0.0], []
    monkeypatch.setattr(netuse.sockdiag, "dump", lambda: listed)

    def set_counts(sockets_at, rx, tx, web):
        (stats / "rx_bytes").write_text(str(rx))
        (stats / "tx_bytes").write_text(str(tx))
        dev(proc, 7, *web)
        dev(proc, 8, *web)
        listed[:] = sockets_at

    ctx = FakeCtx(runs=[(["ip", "-j", "addr"], R.ADDRESSES)])
    use = netuse.Use(clock=lambda: now[0], sleep=lambda s: asyncio.sleep(0))
    set_counts(every(ids, 1000, 2000), 1000, 1000, (100, 200))

    async def go():
        use.last = (now[0], await use.take(ctx))
        now[0] += seconds
        later = every(ids, 3000, 8000) + ([sock(ids, "s9", "1.1.1.1", *new)] if new else [])
        set_counts(later, *port_later, (100 + 4000, 200 + 1000))
        return await use.read(ctx, {})
    return asyncio.run(go())


def test_only_sockets_that_cross_the_line_count_and_containers_have_their_rows(tmp_path, monkeypatch):
    data = measure(tmp_path, monkeypatch)
    rows = {a["name"]: a for a in data["apps"]}
    assert set(rows) == {"claude", "web", "host-one"}             # not mongod, nginx, docker-proxy, resolver
    claude, web, host = rows["claude"], rows["web"], rows["host-one"]
    assert (claude["kind"], claude["up_bps"], claude["down_bps"]) == ("process", 1000, 3000)
    assert (web["kind"], web["down_bps"], web["up_bps"]) == ("container", 2000, 500)
    assert (host["kind"], host["sockets"]) == ("container", 1)                 # from its socket, no second row
    # the port: 20000 down, 8000 up in 2 s, less what the rows hold
    assert data["other"] == {"up_bps": max(8000 - 2000 - 1000 - 2000, 0) / 2,
                             "down_bps": (20000 - 6000 - 4000 - 6000) / 2}


def test_a_container_that_uses_the_network_of_another_has_no_row_of_its_own(tmp_path, monkeypatch):
    shared = tmp_path / "cg" / f"docker-{'c' * 64}.scope"
    shared.mkdir(parents=True)
    (shared / "cgroup.procs").write_text("7\n")                    # in the network of `web`: the same figures
    sidecar = ("c" * 64, "sidecar", "container:" + "b" * 64)
    data = measure(tmp_path, monkeypatch, docker=[*DOCKER, sidecar])
    assert {a["name"] for a in data["apps"]} == {"claude", "web", "host-one"}


def test_other_is_never_below_0_when_containers_talk_to_each_other(tmp_path, monkeypatch):
    data = measure(tmp_path, monkeypatch, port_later=(1500, 1100))
    assert data["other"] == {"up_bps": 0, "down_bps": 0}


def test_a_new_socket_counts_in_full(tmp_path, monkeypatch):
    data = measure(tmp_path, monkeypatch, new=(4000, 6000, 109))
    curl = next(a for a in data["apps"] if a["name"] == "curl")
    assert (curl["up_bps"], curl["down_bps"]) == (2000, 3000)


def test_names_come_from_the_container_the_process_the_app_or_the_service():
    containers = {"a" * 64: "cvat"}
    assert netuse.label("x", "/system.slice/docker-" + "a" * 64 + ".scope", containers) == ("cvat", "container")
    assert netuse.label("chrome", "/a/app-gnome-google\\x2dchrome-4242.scope", {}) == ("google-chrome", "app")
    assert netuse.label("node", "/user.slice/app.slice/bot.service", {}) == ("node", "process")
    assert netuse.label("", "/system.slice/ollama.service", {}) == ("ollama", "service")
    assert netuse.needs_program(TERMINAL) and netuse.needs_program("/system.slice/ollama.service")
    assert not netuse.needs_program(HOST_SCOPE) and not netuse.needs_program("/a/app-gnome-x-1.scope")


def test_a_name_with_other_letters_is_read_as_it_was_written():
    assert netuse.label("", "/a/app-gnome-caf\\xc3\\xa9\\x2dbar-7.scope", {}) == ("café-bar", "app")


def test_a_program_in_a_group_that_is_not_known_yet_gets_its_name_as_soon_as_the_group_is(tmp_path, monkeypatch):
    """A new terminal has a group of its own, and the groups are walked every ten seconds at most."""
    world(tmp_path, monkeypatch, [])
    held(tmp_path, monkeypatch)
    now = [0.0]
    use = netuse.Use(clock=lambda: now[0])
    use.groups.path(1)                                          # walked just now, before the terminal was opened
    tab = tmp_path / "groups" / "user.slice" / "vte-spawn-8a1b.scope"
    tab.mkdir()
    (tab / "cgroup.procs").write_text("109\n")
    one = {"sk": "s", "peer": ipaddress.ip_address("1.1.1.1"), "sent": 1, "received": 1, "inode": 109,
           "group": os.stat(tab).st_ino}
    monkeypatch.setattr(netuse.sockdiag, "dump", lambda: [dict(one)])

    def name():
        return use._sample([], set(), [])["sockets"]["s"][0][0]
    assert name() == "unknown"
    now[0] = 10.0
    assert name() == "curl"


def test_a_docker_that_answers_late_does_not_lower_the_first_figures(tmp_path, monkeypatch):
    stats, _ = world(tmp_path, monkeypatch, [])
    now = [0.0]

    def carried(rx):
        (stats / "rx_bytes").write_text(str(rx))
        (stats / "tx_bytes").write_text("0")

    def docker():
        now[0] += 3.0
        return []

    async def sleep(seconds):
        now[0] += seconds
        carried(8000)
    carried(0)
    monkeypatch.setattr(netuse, "_docker", docker)
    monkeypatch.setattr(netuse.sockdiag, "dump", lambda: [])
    ctx = FakeCtx(runs=[(["ip", "-j", "addr"], "[]")])
    answer = asyncio.run(netuse.Use(clock=lambda: now[0], sleep=sleep).read(ctx, {}))
    assert answer["other"]["down_bps"] == 8000                  # in the one second between the two samples


def test_the_first_reading_waits_a_second_for_two_samples(tmp_path, monkeypatch):
    stats, proc = world(tmp_path, monkeypatch, [])
    (stats / "rx_bytes").write_text("1")
    (stats / "tx_bytes").write_text("1")
    slept = []

    async def sleep(seconds):
        slept.append(seconds)
    monkeypatch.setattr(netuse.sockdiag, "dump", lambda: [])
    use = netuse.Use(clock=lambda: 100.0 + len(slept), sleep=sleep)
    ctx = FakeCtx(runs=[(["ip", "-j", "addr"], "[]")])
    assert asyncio.run(use.read(ctx, {})) == {"apps": [], "other": {"up_bps": 0, "down_bps": 0}}
    assert slept == [1.0]


def test_a_kernel_that_does_not_answer_is_said_and_not_shown_as_no_traffic(tmp_path, monkeypatch):
    world(tmp_path, monkeypatch, [])

    def dump():
        raise OSError("no netlink")
    monkeypatch.setattr(netuse.sockdiag, "dump", dump)
    ctx = FakeCtx(runs=[(["ip", "-j", "addr"], "[]")])
    with pytest.raises(VpcError, match="does not list the connections"):
        asyncio.run(netuse.Use(sleep=lambda s: asyncio.sleep(0)).read(ctx, {}))


def test_docker_is_not_connected_to_when_it_does_not_run(tmp_path, monkeypatch):
    monkeypatch.setattr(netuse, "DOCKER_PID", str(tmp_path / "none"))
    monkeypatch.setattr(netuse, "DOCKER_SOCKET", str(tmp_path / "none"))
    called = []
    monkeypatch.setattr(netuse.unixhttp, "get_json", lambda *a, **k: called.append(a))
    assert netuse._docker() == [] and called == []
    pid = tmp_path / "pid"
    pid.write_text("1")
    monkeypatch.setattr(netuse, "DOCKER_PID", str(pid))
    monkeypatch.setattr(netuse.unixhttp, "get_json", lambda *a, **k: [{"Id": "c" * 64, "Names": ["/x"],
                        "HostConfig": {"NetworkMode": "host"}, "Env": ["SECRET=1"]}])
    assert netuse._docker() == [("c" * 64, "x", "host")]
    assert os.path.exists(pid)
