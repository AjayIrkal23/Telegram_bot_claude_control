"""The record of the traffic with a clock and a state folder of the test, and what each program and container uses."""
import asyncio
import json
import os
import time

import pytest
from vpc.agent.areas import network
from vpc.agent.network import counters, netuse, record
from vpc.tests.data.net_dev import recorded as R
from vpc.tests.data.net_dev.fakes import Clock, FakeCtx

START = time.mktime((2026, 12, 23, 10, 30, 0, 0, 0, -1))
HOUR = int(time.mktime((2026, 12, 23, 10, 0, 0, 0, 0, -1)))


def a_record(tmp_path, clock, counts, boot):
    return record.Record(str(tmp_path / "usage.json"), clock, read=lambda: counts, boot=lambda: boot[0])


def test_the_first_reading_only_sets_the_start_and_the_hours_add_up(tmp_path):
    clock, counts, boot = Clock(START), {"wlp": (1000, 100)}, ["b1"]
    kept = a_record(tmp_path, clock, counts, boot)
    kept.tick()
    assert kept.history("wlp", "hour") == {"since": int(START), "rows": []}
    for minute in (1, 2):
        clock.at = START + 60 * minute
        counts["wlp"] = (1000 + 500 * minute, 100 + 50 * minute)
        kept.tick()
    assert kept.history("wlp", "hour")["rows"] == [{"start": HOUR, "rx": 1000, "tx": 100}]
    clock.at = START + 3600
    counts["wlp"] = (3000, 300)
    kept.tick()
    rows = kept.history("wlp", "hour")["rows"]
    assert [(r["start"], r["rx"]) for r in rows] == [(HOUR, 1000), (HOUR + 3600, 1000)]
    assert kept.history("wlp", "day")["rows"][0]["rx"] == 2000 == kept.history("wlp", "month")["rows"][0]["rx"]


def test_a_restart_of_the_agent_goes_on_a_new_boot_and_a_counter_that_went_back_count_from_0(tmp_path):
    clock, counts, boot = Clock(START), {"wlp": (1000, 100)}, ["b1"]
    kept = a_record(tmp_path, clock, counts, boot)
    kept.tick()
    counts["wlp"] = (2000, 200)
    kept.tick()
    kept.save()
    anew = a_record(tmp_path, clock, counts, boot)                  # the agent starts again, same boot
    counts["wlp"] = (2500, 260)
    anew.tick()
    assert anew.history("wlp", "day")["rows"][0]["rx"] == 1500
    boot[0], counts["wlp"] = "b2", (4000, 400)     # the PC starts again: what is there is new, also when it is more
    anew.tick()
    assert anew.history("wlp", "day")["rows"][0]["rx"] == 5500
    counts["wlp"] = (100, 90)                                       # the port was taken down and up
    anew.tick()
    assert anew.history("wlp", "day")["rows"][0]["rx"] == 5600 and anew.history("wlp", "day")["rows"][0]["tx"] == 650
    assert anew.history("wlp", "day")["since"] == int(START)


def test_old_buckets_go(tmp_path):
    clock, counts, boot = Clock(START), {"wlp": (0, 0)}, ["b"]
    kept = a_record(tmp_path, clock, counts, boot)
    kept.tick()
    for hour in range(1, 61):
        clock.at = START + 3600 * hour
        counts["wlp"] = (hour, 0)
        kept.tick()
    assert len(kept.history("wlp", "hour")["rows"]) == 48 and len(kept.history("wlp", "day")["rows"]) == 3


def test_the_loop_records_once_a_minute_and_saves_every_five(tmp_path):
    clock, counts, boot = Clock(START), {"wlp": (0, 0)}, ["b"]
    kept = a_record(tmp_path, clock, counts, boot)
    waited = []

    async def sleep(seconds):
        waited.append(seconds)
        counts["wlp"] = (len(waited) * 10, 0)
        if len(waited) == 6:
            raise asyncio.CancelledError
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(record.keep_up(kept, sleep))
    assert waited == [60] * 6 and json.loads((tmp_path / "usage.json").read_text())["last"]["wlp"] == [50, 0]


def test_one_minute_that_fails_does_not_end_the_record(tmp_path):
    readings = []

    def read():
        readings.append(1)
        if len(readings) == 1:
            raise OSError("no space left")
        return {"wlp": (len(readings), 0)}
    kept = record.Record(str(tmp_path / "usage.json"), Clock(START), read=read, boot=lambda: "b")

    async def sleep(seconds):
        if len(readings) == 3:
            raise asyncio.CancelledError
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(record.keep_up(kept, sleep))
    assert kept.history("wlp", "hour")["rows"][0]["rx"] == 1


def test_net_history_answers_from_the_record_of_the_running_agent(tmp_path, monkeypatch):
    ctx = FakeCtx(state_dir=tmp_path)
    kept = a_record(tmp_path, Clock(START), {"wlp": (5, 5)}, ["b"])
    kept.tick()
    monkeypatch.setitem(network.RECORD, str(tmp_path), kept)
    assert asyncio.run(network.history(ctx, {"iface": "wlp", "period": "hour"})) == {"since": int(START), "rows": []}


# per program and per container

LOCAL = "192.168.29.12:5000"


def ss(acked, received, extra=""):
    return (R.socket("s1", LOCAL, "140.82.112.3:443", acked, received, "claude", "/user.slice/app.slice/claude.scope")
            + R.socket("s2", "127.0.0.1:1", "127.0.0.1:2", acked, received, "mongod")          # this PC itself
            + R.socket("s3", LOCAL, "192.168.29.12:9000", acked, received, "nginx")            # its own address
            + R.socket("s4", "172.17.0.1:1", "172.17.0.5:2", acked, received, "docker-proxy")  # a Docker network
            + R.socket("s7", "127.0.0.1:8", "127.0.0.53:53", acked, received, "resolver")       # any loopback address
            + R.socket("s5", "[::ffff:192.168.29.12]:6", "[::ffff:127.0.0.1]:7", acked, received, "py")
            + R.socket("s6", LOCAL, "151.101.1.1:443", acked, received,
                       cgroup="/system.slice/docker-" + "a" * 64 + ".scope")                  # host network
            + extra)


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


def measure(tmp_path, monkeypatch, docker=DOCKER, seconds=2.0, extra_later="", port_later=(21000, 9000)):
    stats, proc = world(tmp_path, monkeypatch, docker)
    now = [0.0]

    def set_counts(sockets_at, rx, tx, web):
        (stats / "rx_bytes").write_text(str(rx))
        (stats / "tx_bytes").write_text(str(tx))
        dev(proc, 7, *web)
        dev(proc, 8, *web)
        ctx.runs = [(["ss"], sockets_at), (["ip", "-j", "addr"], R.ADDRESSES)]

    ctx = FakeCtx()
    use = netuse.Use(clock=lambda: now[0], sleep=lambda s: asyncio.sleep(0))
    set_counts(ss(1000, 2000), 1000, 1000, (100, 200))

    async def go():
        use.last = (now[0], await use.take(ctx))
        now[0] += seconds
        set_counts(ss(3000, 8000, extra_later), *port_later, (100 + 4000, 200 + 1000))
        return await use.read(ctx, {})
    return asyncio.run(go())


def test_only_sockets_that_cross_the_line_count_and_containers_have_their_rows(tmp_path, monkeypatch):
    data = measure(tmp_path, monkeypatch)
    rows = {a["name"]: a for a in data["apps"]}
    assert set(rows) == {"claude", "web", "host-one"}                 # not mongod, nginx, docker-proxy, py
    claude, web, host = rows["claude"], rows["web"], rows["host-one"]
    assert (claude["kind"], claude["up_bps"], claude["down_bps"]) == ("process", 1000, 3000)
    assert (web["kind"], web["down_bps"], web["up_bps"]) == ("container", 2000, 500)
    assert (host["kind"], host["sockets"]) == ("container", 1)                          # from ss, no second row
    # the port: 20000 down, 8000 up in 2 s, less what the rows hold
    assert data["other"] == {"up_bps": max(8000 - 2000 - 1000 - 2000, 0) / 2,
                             "down_bps": (20000 - 6000 - 4000 - 6000) / 2}


def test_other_is_never_below_0_when_containers_talk_to_each_other(tmp_path, monkeypatch):
    data = measure(tmp_path, monkeypatch, port_later=(1500, 1100))
    assert data["other"] == {"up_bps": 0, "down_bps": 0}


def test_a_new_socket_counts_in_full(tmp_path, monkeypatch):
    new = R.socket("s9", LOCAL, "1.1.1.1:443", 4000, 6000, "curl")
    data = measure(tmp_path, monkeypatch, extra_later=new)
    curl = next(a for a in data["apps"] if a["name"] == "curl")
    assert (curl["up_bps"], curl["down_bps"]) == (2000, 3000)


def test_names_come_from_the_container_the_process_the_app_or_the_service():
    containers = {"a" * 64: "cvat"}
    assert netuse.label("x", "/system.slice/docker-" + "a" * 64 + ".scope", containers) == ("cvat", "container")
    assert netuse.label("chrome", "/user.slice/app.slice/app-gnome-x-1.scope", {}) == ("chrome", "process")
    assert netuse.label("", "/a/app-gnome-google\\x2dchrome-4242.scope", {}) == ("google-chrome", "app")
    assert netuse.label("", "/system.slice/ollama.service", {}) == ("ollama", "service")


def test_the_first_reading_waits_a_second_for_two_samples(tmp_path, monkeypatch):
    stats, proc = world(tmp_path, monkeypatch, [])
    (stats / "rx_bytes").write_text("1")
    (stats / "tx_bytes").write_text("1")
    slept = []

    async def sleep(seconds):
        slept.append(seconds)
    use = netuse.Use(clock=lambda: 100.0 + len(slept), sleep=sleep)
    ctx = FakeCtx(runs=[(["ss"], ""), (["ip", "-j", "addr"], "[]")])
    assert asyncio.run(use.read(ctx, {})) == {"apps": [], "other": {"up_bps": 0, "down_bps": 0}}
    assert slept == [1.0]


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
