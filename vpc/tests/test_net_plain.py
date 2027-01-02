"""A PC whose network NetworkManager does not run, as every Ubuntu Server (contracts 29): no nmcli at all, or one that
says that NetworkManager does not run."""
import asyncio
import json
import shutil
import ssl
import subprocess
from pathlib import Path

import pytest
from vpc.agent.areas import network as area
from vpc.agent.context import VpcError
from vpc.agent.network import commands, counters, speed, status, wifi
from vpc.tests.data.net_dev.fakes import FakeCtx, net_folder

SENTENCE = "mercy manages its network with systemd-networkd; that is changed at the PC."
STOPPED = (["nmcli"], 8, "", "Error: NetworkManager is not running.\n")


class Server(FakeCtx):
    """No nmcli: a program that is not there cannot be started (vpc/agent/env.py)."""

    async def run(self, argv, stdin=None, timeout=20, env=None):
        if argv[0] == "nmcli":
            raise VpcError("not_supported", "nmcli is not installed here.")
        return await super().run(argv, stdin, timeout, env)


def link(name, flags, *addresses, kind="", link_type="ether", mac="52:54:00:76:70:63"):
    info = {"linkinfo": {"info_kind": kind}} if kind else {}
    return {"ifname": name, "flags": flags, "link_type": link_type, "address": mac,
            "addr_info": [{"family": family, "local": local, "prefixlen": prefix, "scope": scope}
                          for family, local, prefix, scope in addresses]} | info


UP = ["BROADCAST", "MULTICAST", "UP", "LOWER_UP"]
LINKS = json.dumps([
    link("lo", ["LOOPBACK", "UP", "LOWER_UP"], ("inet", "127.0.0.1", 8, "host"), link_type="loopback"),
    link("enp0s2", UP, ("inet", "10.0.2.15", 24, "global"), ("inet6", "fec0::5054:ff:fe76:7063", 64, "site"),
         ("inet6", "fe80::5054:ff:fe76:7063", 64, "link")),
    link("enp0s3", ["BROADCAST", "MULTICAST", "UP"], mac="52:54:00:00:00:02"),
    link("docker0", UP, ("inet", "172.17.0.1", 16, "global"), kind="bridge"),
    link("veth1", UP, kind="veth"),
    link("wg0", ["POINTOPOINT", "NOARP", "UP", "LOWER_UP"], ("inet", "10.9.0.2", 32, "global"), kind="wireguard",
         link_type="none"),
])
ROUTES = json.dumps([{"dst": "default", "gateway": "10.0.2.2", "dev": "enp0s2"}])
SERVERS = "Global: 127.0.0.77\nLink 2 (enp0s2): 10.0.2.3 fec0::3\nLink 4 (docker0):\n"
RUNS = [(["ip", "-d", "-j", "address", "show"], LINKS), (["ip", "-j", "route", "show", "default"], ROUTES),
        (["ip", "-j", "-6", "route"], "[]"), (["resolvectl", "dns"], SERVERS)]


@pytest.fixture
def ports(tmp_path, monkeypatch):
    def make(hardware: dict, virtual=()):
        net_folder(tmp_path, hardware, virtual)
        monkeypatch.setattr(counters, "NET", str(tmp_path))
        monkeypatch.setattr(counters, "RATES", counters.sampler(iter(range(100)).__next__, lambda s: None))
        monkeypatch.setattr(status.shutil, "which", lambda name: None)
    return make


@pytest.mark.parametrize("stopped", [False, True], ids=["not installed", "not running"])
def test_the_network_is_read_from_ip_and_resolvectl_in_the_same_fields(ports, stopped):
    ports({"enp0s2": "1000", "enp0s3": "-1"}, ("lo", "docker0", "veth1", "wg0"))
    runs = [*RUNS, (["gsettings"], 1, "", "no schema")]
    ctx = FakeCtx(runs=[*runs, STOPPED]) if stopped else Server(runs=runs)
    data = asyncio.run(status.Status().read(ctx, {}))
    assert [d["iface"] for d in data["devices"]] == ["enp0s2", "enp0s3", "wg0"]
    first, second, tunnel = data["devices"]
    assert first == first | {
        "type": "ethernet", "state": "connected", "connection": None, "uuid": None, "mac": "52:54:00:76:70:63",
        "ip4": "10.0.2.15/24", "ip6": "fec0::5054:ff:fe76:7063/64", "gateway": "10.0.2.2",
        "dns": ["10.0.2.3", "fec0::3"], "uplink": True, "speed_mbps": 1000, "readonly": True}
    assert second == second | {"state": "unavailable", "ip4": None, "gateway": None, "dns": [], "uplink": False,
                               "readonly": True}
    assert tunnel["type"] == "wireguard" and tunnel["mac"] is None
    assert data["wifi"] is None and data["connectivity"] == "unknown" and data["hotspot"]["active"] is False
    assert set(data) == {"devices", "wifi", "connectivity", "warp", "proxy", "hotspot"}
    assert set(first) == {"iface", "type", "state", "connection", "uuid", "mac", "speed_mbps", "rx_bps", "tx_bps",
                          "ip4", "ip6", "gateway", "dns", "uplink", "readonly"}


def test_a_long_list_of_name_servers_is_read_to_its_end(ports):
    """resolvectl breaks its line at 80 columns and goes on below it, eight blanks in."""
    ports({"enp0s2": "1000"})
    wrapped = ("Global:\nLink 2 (enp0s2): 192.168.100.101 192.168.100.102 2001:4860:4860::8888\n"
               "        2001:4860:4860::8844\n")
    ctx = Server(runs=[*RUNS[:3], (["resolvectl", "dns"], wrapped), (["gsettings"], 1, "", "")])
    data = asyncio.run(status.Status().read(ctx, {}))
    assert data["devices"][0]["dns"] == ["192.168.100.101", "192.168.100.102", "2001:4860:4860::8888",
                                         "2001:4860:4860::8844"]


def test_name_servers_set_for_the_whole_pc_are_those_of_the_port_that_leads_out(ports):
    ports({"enp0s2": "1000", "enp0s3": "-1"})
    ctx = Server(runs=[*RUNS[:3], (["resolvectl", "dns"], "Global: 9.9.9.9\nLink 2 (enp0s2):\n"),
                       (["gsettings"], 1, "", "")])
    data = asyncio.run(status.Status().read(ctx, {}))
    assert {d["iface"]: d["dns"] for d in data["devices"]} == {"enp0s2": ["9.9.9.9"], "enp0s3": [], "wg0": []}


def test_a_wifi_card_without_networkmanager_is_said_as_iw_says_it(ports):
    ports({"wlan0": ""})
    Path(counters.NET, "wlan0", "wireless").mkdir()
    links = json.dumps([link("wlan0", UP, ("inet", "192.168.1.5", 24, "global"))])
    heard = "Connected to aa:bb\n\tSSID: Home\n\tfreq: 2417\n\tsignal: -40 dBm\n\ttx bitrate: 39.0 MBit/s\n"
    ctx = Server(runs=[(["ip", "-d", "-j"], links), (["ip", "-j"], "[]"), (["resolvectl"], ""), (["iw", "dev"], heard),
                       (["gsettings"], 1, "", "")])
    data = asyncio.run(status.Status().read(ctx, {}))
    assert data["wifi"] == {"enabled": True, "iface": "wlan0", "ssid": "Home", "signal": None, "freq": 2417,
                            "bitrate": 39.0}
    assert data["devices"][0]["type"] == "wifi"


@pytest.mark.parametrize("ctx", [Server(), FakeCtx(runs=[STOPPED])], ids=["not installed", "not running"])
def test_the_wifi_topic_says_the_sentence_of_the_contract(ctx):
    with pytest.raises(VpcError) as found:
        asyncio.run(wifi.wifi(ctx, {}))
    assert (found.value.code, found.value.msg) == ("not_supported", SENTENCE)
    assert asyncio.run(area.caps(ctx))["nm"] is False


def test_the_names_of_other_devices_are_still_listed(tmp_path, monkeypatch):
    hosts = tmp_path / "hosts"
    hosts.write_text("127.0.0.1 localhost\n192.168.1.9 nas\n")
    monkeypatch.setattr(wifi, "HOSTS", str(hosts))
    answer = asyncio.run(wifi.saved(Server(), {}))
    assert answer["rows"] == [] and {"ip": "192.168.1.9", "name": "nas"} in answer["hosts"]


def test_a_pc_with_networkmanager_keeps_the_answer_of_the_program_even_with_an_unmanaged_cable():
    """A cable that NetworkManager leaves alone does not make it a PC without NetworkManager."""
    ctx = FakeCtx(runs=[(commands.RUNNING, "running\n"),
                        (["nmcli", "-t", "-f", "UUID,NAME"], 4, "", "Error: broken\n")])
    with pytest.raises(VpcError) as found:
        asyncio.run(commands.out(ctx, ["nmcli", "-t", "-f", "UUID,NAME", "connection", "show"]))
    assert (found.value.code, found.value.msg) == ("failed", "Error: broken")
    assert asyncio.run(area.caps(ctx))["nm"] is True


@pytest.mark.skipif(not shutil.which("openssl"), reason="openssl is not here")
def test_the_speed_test_trusts_the_authorities_of_the_system(tmp_path, monkeypatch):
    """With a list of its own it refused a company's authority, and the test server of the machines."""
    ca, key = tmp_path / "ca.pem", tmp_path / "ca.key"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
                    "-days", "2", "-subj", "/CN=company", "-keyout", key, "-out", ca, "-addext",
                    "basicConstraints=critical,CA:TRUE", "-addext", "subjectAltName=DNS:localhost"],
                   check=True, capture_output=True)
    monkeypatch.setenv("SSL_CERT_FILE", str(ca))

    async def reach():
        serving = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        serving.load_cert_chain(ca, key)

        async def answer(reader, writer):
            await reader.readuntil(b"\r\n\r\n")
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok")
            await writer.drain()
            writer.close()

        server = await asyncio.start_server(answer, "127.0.0.1", 0, ssl=serving)
        async with server, speed.client() as line:
            return (await line.get(f"https://localhost:{server.sockets[0].getsockname()[1]}/")).text

    assert asyncio.run(reach()) == "ok"
