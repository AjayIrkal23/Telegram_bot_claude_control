"""A Docker that is stopped or silent, a systemd that says nothing, a port that cannot send: what is not known is said,
and nothing is started by looking."""
import asyncio
import json
import socket
import threading

import pytest

from vpc.agent.system import containers, impact, sysfs
from vpc.common import protect
from vpc.common.protocol import VpcError
from vpc.tests.data.system.fakes import FakeCtx


@pytest.fixture
def stopped(tmp_path, monkeypatch):
    """Docker is stopped; systemd still holds its socket and would start it for anybody who connects."""
    monkeypatch.setattr(containers, "SOCKET", str(tmp_path / "docker.sock"))
    monkeypatch.setattr(containers, "DOCKER_PID", str(tmp_path / "docker.pid"))
    woken = []
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(tmp_path / "docker.sock"))
    server.listen(4)

    def wait():
        try:
            while True:
                server.accept()[0].close()
                woken.append(True)
        except OSError:
            pass
    other = threading.Thread(target=wait, daemon=True)
    other.start()
    yield tmp_path, woken
    server.shutdown(socket.SHUT_RDWR)
    server.close()
    other.join(5)


@pytest.mark.parametrize("read", [
    lambda ctx: containers.read(ctx, {}), lambda ctx: containers.logs(ctx, {"id": "a" * 64, "follow": True}, None)])
def test_a_page_that_is_still_open_does_not_start_a_docker_that_was_stopped(stopped, read):
    with pytest.raises(VpcError) as error:
        asyncio.run(read(FakeCtx("girni")))
    assert error.value.code == "not_supported" and error.value.msg == "Docker does not run on girni."
    assert not stopped[1]


NOBODY = (["loginctl", "list-sessions"], "")
QUIET = "inactive\n" * len(protect.GIRNI_DEPENDS["service"])


def of_girni(monkeypatch, states: str) -> dict:
    monkeypatch.setattr(impact, "_programs", lambda: [])
    ctx = FakeCtx("girni", runs=[NOBODY, (["systemctl", "is-active"], 3, states, "")])
    return asyncio.run(impact.impact(ctx, {}))


def test_a_docker_that_does_not_answer_is_named_before_a_restart(stopped, monkeypatch):
    assert of_girni(monkeypatch, QUIET)["running"] == []                    # stopped: nothing of it runs
    (stopped[0] / "docker.pid").write_text("1")
    [row] = of_girni(monkeypatch, QUIET)["running"]
    assert "containers" in row["name"] and "did not say" in row["why"]


def test_a_systemd_that_says_nothing_is_not_taken_for_one_where_nothing_runs(stopped, monkeypatch):
    """The sheet would say "No program that others depend on stops." and he would restart the PC under his colleagues."""
    with pytest.raises(VpcError) as error:
        of_girni(monkeypatch, "")
    assert error.value.code == "failed" and "did not say" in error.value.msg


@pytest.fixture
def two_ports(tmp_path, monkeypatch):
    for name in ("enp1", "enp2"):
        (tmp_path / f"class/net/{name}/device/x").mkdir(parents=True)
    monkeypatch.setattr(sysfs, "SYS", str(tmp_path))
    ports = [{"ifname": f"enp{i}", "addr_info": [{"broadcast": f"10.0.{i}.255"}]} for i in (1, 2)]
    return FakeCtx(config={"wake": {"girni": "04:42:1a:1b:a6:0c"}}, runs=[(["ip", "-j"], json.dumps(ports))])


def test_a_port_that_cannot_send_does_not_keep_the_signal_from_the_other(two_ports, monkeypatch):
    sent, dead = [], {"10.0.1.255"}

    def send(packet, address):
        if address in dead:
            raise OSError(101, "Network is unreachable")
        sent.append(address)
    monkeypatch.setattr(impact, "send", send)
    asyncio.run(impact.wake(two_ports, {"name": "girni"}))
    assert sent == ["10.0.2.255"]
    dead.add("10.0.2.255")
    with pytest.raises(VpcError) as error:                                  # never "Signal sent." when none went out
        asyncio.run(impact.wake(two_ports, {"name": "girni"}))
    assert error.value.code == "failed" and "can send the signal" in error.value.msg
