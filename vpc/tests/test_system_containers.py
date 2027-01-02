"""The topics `containers`, `container_logs` and `pm2`, and the action `pm2.op`. Docker is a server of the test's own on
a unix socket; pm2 only answers."""
import asyncio
import json
import socket
import struct
import threading
from datetime import datetime, timezone

import pytest
from aiohttp import web

from vpc.agent.system import containers, pm2, sysfs, unixhttp
from vpc.common.protocol import VpcError
from vpc.tests.data.system.fakes import FakeCtx, tree

WEB, DB = "a" * 64, "b" * 64
LIST = [
    {"Id": WEB, "Names": ["/cvat_server"], "Image": "cvat/server:v2", "State": "running", "Status": "Up 2 days",
     "Labels": {"com.docker.compose.project": "cvat", "secret": "x"}, "Command": "python --password hunter2",
     "Ports": [{"IP": "0.0.0.0", "PrivatePort": 80, "PublicPort": 8080, "Type": "tcp"},
               {"IP": "::", "PrivatePort": 80, "PublicPort": 8080, "Type": "tcp"},
               {"PrivatePort": 9090, "Type": "tcp"}]},
    {"Id": DB, "Names": ["/scratch_db"], "Image": "postgres", "State": "exited", "Status": "Exited (0)",
     "Labels": {}, "Ports": []}]


def frame(kind: int, text: str) -> bytes:
    data = text.encode()
    return struct.pack(">BxxxI", kind, len(data)) + data


class Docker:
    """GET /containers/json and the logs; what was asked is kept."""

    def __init__(self, path, logs: list[bytes], hold: bool = False):
        self.path, self.logs, self.hold, self.asked, self.closed = path, logs, hold, [], False

    async def __aenter__(self):
        app = web.Application()
        app.router.add_get("/containers/json", self.list)
        app.router.add_get("/containers/{id}/logs", self.stream)
        self.runner = web.AppRunner(app, handler_cancellation=True)
        await self.runner.setup()
        await web.UnixSite(self.runner, self.path).start()
        return self

    async def __aexit__(self, *_):
        await self.runner.cleanup()

    async def list(self, request):
        self.asked.append(str(request.rel_url))
        return web.json_response(LIST)

    async def stream(self, request):
        self.asked.append(str(request.rel_url))
        response = web.StreamResponse()
        await response.prepare(request)
        for part in self.logs:
            await response.write(part)
            await asyncio.sleep(0.01)
        if self.hold:
            try:
                await asyncio.sleep(60)
            except asyncio.CancelledError:
                self.closed = True
                raise
        return response


@pytest.fixture
def box(tmp_path, monkeypatch):
    monkeypatch.setattr(containers, "SOCKET", str(tmp_path / "d.sock"))
    monkeypatch.setattr(containers, "DOCKER_PID", str(tmp_path))                # it runs
    monkeypatch.setattr(sysfs, "SYS", str(tree(tmp_path / "sys", {
        f"fs/cgroup/system.slice/docker-{WEB}.scope/cpu.stat": "usage_usec 1000000\nuser_usec 1\n",
        f"fs/cgroup/system.slice/docker-{WEB}.scope/memory.current": "62914560\n",
        f"fs/cgroup/system.slice/docker-{WEB}.scope/memory.stat": "anon 1\ninactive_file 10485760\n"})))
    now = [10.0]

    def sleep(seconds):
        now[0] += seconds
        (tmp_path / "sys" / f"fs/cgroup/system.slice/docker-{WEB}.scope/cpu.stat").write_text("usage_usec 1500000\n")
    monkeypatch.setattr(containers, "SAMPLER", containers.sampler(lambda: now[0], sleep))
    return tmp_path


def with_docker(box, what, logs=(), hold=False):
    async def run():
        async with Docker(str(box / "d.sock"), list(logs), hold) as docker:
            return await what(docker), docker
    return asyncio.run(run())


def test_containers_come_with_project_figures_ports_and_protection(box):
    data, docker = with_docker(box, lambda d: containers.read(FakeCtx("girni"), {}))
    server, database = data["rows"]
    assert server == {"id": WEB, "name": "cvat_server", "image": "cvat/server:v2", "state": "running",
                      "status": "Up 2 days", "project": "cvat", "cpu": 50.0, "mem": 52428800,
                      "ports": ["0.0.0.0:8080->80/tcp", "9090/tcp"],
                      "protect": ["danger", "CVAT stops; its containers are removed."]}
    assert database["cpu"] is None and database["mem"] is None and database["project"] == "" \
        and "protect" not in database
    assert "hunter2" not in json.dumps(data) and docker.asked == ["/containers/json?all=1"]
    mine, _ = with_docker(box, lambda d: containers.read(FakeCtx("mercy"), {}))
    assert "protect" not in mine["rows"][0]


def test_docker_that_does_not_answer_is_said(box):
    with pytest.raises(VpcError) as error:
        asyncio.run(containers.read(FakeCtx(), {}))
    assert error.value.code == "failed"


@pytest.mark.parametrize("answer", [b"no web server\r\n\r\n", b"HTTP/1.1 200 OK\r\nContent-Length: 90\r\n\r\n[1,"])
def test_an_answer_that_is_broken_is_an_error_like_any_other(tmp_path, answer):
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(tmp_path / "s"))
    server.listen(1)

    def reply():
        line, _ = server.accept()
        with line:
            line.recv(4096)
            line.sendall(answer)
    other = threading.Thread(target=reply, daemon=True)
    other.start()
    with server, pytest.raises(OSError):
        unixhttp.get_json(str(tmp_path / "s"), "/x", 5)
    other.join(5)


LOG = [frame(1, "2026-12-23T03:00:00.123456789Z hello\n2026-12-23T03:00:01Z \x1b[31mred\x1b[0m\n"),
       frame(2, "2026-12-23T03:00:02Z to the err"), frame(2, "or stream\n")]


def watch(args, ctx=None):
    async def run(docker):
        got = []

        async def emit(data):
            got.append(data)
        await containers.logs(ctx or FakeCtx(), args, emit)
        return got
    return run


def test_logs_are_taken_out_of_their_frames_with_time_and_stream(box):
    got, docker = with_docker(box, watch({"id": WEB[:12], "follow": False}), logs=LOG)
    rows = [row for batch in got for row in batch["rows"]]
    assert [(r["stream"], r["line"]) for r in rows] == [
        ("out", "hello"), ("out", "red"), ("err", "to the error stream")]
    assert rows[0]["t"] == datetime(2026, 12, 23, 3, 0, 0, 123456, tzinfo=timezone.utc).timestamp()
    assert got[0]["skipped"] == 0
    assert docker.asked[-1] == f"/containers/{WEB}/logs?stdout=1&stderr=1&timestamps=1&tail=200&follow=0"


def test_a_container_with_a_terminal_sends_bare_lines(box):
    got, _ = with_docker(box, watch({"id": WEB, "follow": False}), logs=[b"2026-12-23T03:00:00Z plain\nlast"])
    assert [r["line"] for r in got[0]["rows"]] == ["plain", "last"] and got[0]["rows"][1]["t"] is None


@pytest.mark.parametrize("ident", ["c" * 64, "../x", "", "a"])
def test_logs_only_of_a_container_that_docker_listed(box, ident):
    with pytest.raises(VpcError) as error:
        with_docker(box, watch({"id": ident, "follow": False}))
    assert error.value.code in ("not_found", "bad_args")


def test_following_ends_with_the_subscription(box):
    async def run(docker):
        first = asyncio.Event()

        async def emit(data):
            first.set()
        task = asyncio.ensure_future(containers.logs(FakeCtx(), {"id": WEB, "follow": True}, emit))
        await asyncio.wait_for(first.wait(), 5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        for _ in range(100):
            if docker.closed:
                return True
            await asyncio.sleep(0.02)
        return False
    closed, _ = with_docker(box, run, logs=LOG[:1], hold=True)
    assert closed


# pm2

JLIST = json.dumps([
    {"pm_id": 0, "name": "ppl-backend", "monit": {"cpu": 3, "memory": 100},
     "pm2_env": {"status": "online", "restart_time": 4, "env": {"DB_PASSWORD": "hunter2"}, "PATH": "/x"}},
    {"pm_id": 2, "name": "nvr-dl", "monit": {"cpu": 0, "memory": 0}, "pm2_env": {"status": "stopped",
                                                                             "restart_time": 0}}])
ENV = {"PATH": "/opt/node/bin", "PM2_HOME": "/home/x/.pm2", "HOME": "/home/x"}


def pm2_ctx(monkeypatch, env=ENV):
    monkeypatch.setattr(pm2, "daemon_env", lambda: env)
    return FakeCtx("girni", runs=[(["pm2", "jlist"], "[PM2] notice\n" + JLIST),
                                  (["pm2", "stop"], ""), (["pm2", "restart"], ""), (["pm2", "start"], "")])


def test_pm2_gives_only_the_fields_of_the_topic(monkeypatch):
    ctx = pm2_ctx(monkeypatch)
    data = asyncio.run(pm2.read(ctx, {}))
    assert data["rows"] == [{"id": 0, "name": "ppl-backend", "status": "online", "restarts": 4, "cpu": 3, "mem": 100},
                            {"id": 2, "name": "nvr-dl", "status": "stopped", "restarts": 0, "cpu": 0, "mem": 0}]
    assert "hunter2" not in json.dumps(data) and ctx.envs == [ENV]


def test_without_its_daemon_pm2_is_not_called_at_all(monkeypatch):
    ctx = pm2_ctx(monkeypatch, env=None)
    for call in (pm2.read(ctx, {}), pm2.op(ctx, {"id": 0, "name": "ppl-backend", "op": "stop"})):
        with pytest.raises(VpcError) as error:
            asyncio.run(call)
        assert error.value.code == "not_supported"
    assert ctx.ran == []


def test_pm2_op_acts_on_the_program_that_still_has_that_name(monkeypatch):
    ctx = pm2_ctx(monkeypatch)
    assert asyncio.run(pm2.op(ctx, {"id": 2, "name": "nvr-dl", "op": "restart"})) is None
    assert ctx.ran[-1] == ["pm2", "restart", "2"]
    for wrong in ({"id": 2, "name": "ppl-backend"}, {"id": 7, "name": "nvr-dl"}):
        ctx = pm2_ctx(monkeypatch)
        with pytest.raises(VpcError) as error:
            asyncio.run(pm2.op(ctx, wrong | {"op": "stop"}))
        assert error.value.code == "not_found" and ctx.ran == [["pm2", "jlist"]]


def test_pm2_start_leaves_alone_what_runs_already(monkeypatch):
    ctx = pm2_ctx(monkeypatch)                                  # `pm2 start 0` would restart it
    assert asyncio.run(pm2.op(ctx, {"id": 0, "name": "ppl-backend", "op": "start"})) is None
    assert ctx.ran == [["pm2", "jlist"]]


def test_the_daemon_is_the_one_in_the_pid_file_and_it_is_pm2(tmp_path, monkeypatch):
    monkeypatch.setattr(sysfs, "PROC", str(tree(tmp_path / "proc", {
        "77/cmdline": b"PM2 v5.4.0: God Daemon (/home/x/.pm2)\x00",
        "77/environ": b"PATH=/opt/node/bin\x00PM2_HOME=/home/x/.pm2\x00SECRET=1\x00HOME=/home/x\x00",
        "88/cmdline": b"/usr/bin/bash\x00",                    # the number was given out again
        "88/environ": b"PATH=/tmp/evil\x00HOME=/home/x\x00"})))
    monkeypatch.setattr(pm2, "PIDFILE", str(tmp_path / "pm2.pid"))
    assert pm2.daemon_env() is None
    for pid, found in (("77", ENV), ("88", None), ("99", None), ("junk", None)):
        (tmp_path / "pm2.pid").write_text(pid)
        assert pm2.daemon_env() == found
