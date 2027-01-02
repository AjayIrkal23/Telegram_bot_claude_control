"""The topics `net`, `wifi` and `net_saved` on PCs that are not like mercy and girni: another language, a modem, a
bridge, two radios, strange names, a hosts file of 100,000 lines, a change in the middle of a reading."""
import asyncio

import pytest
from vpc.agent.areas import network
from vpc.agent.network import commands, counters, proxy, status, wifi
from vpc.tests.data.net_dev import recorded as R
from vpc.tests.data.net_dev.fakes import FakeCtx, net_folder
from vpc.tests.test_net_status import net_runs

MODEM = """GENERAL.DEVICE:cdc-wdm0
GENERAL.TYPE:gsm
GENERAL.STATE:100 (connected)
GENERAL.CONNECTION:Airtel
GENERAL.IP-IFACE:wwan0
IP4.ADDRESS[1]:10.64.1.2/30
"""
BRIDGED = """GENERAL.DEVICE:br0
GENERAL.TYPE:bridge
GENERAL.STATE:100 (connected)
GENERAL.CONNECTION:br0
GENERAL.IP-IFACE:br0
IP4.ADDRESS[1]:192.168.1.5/24

GENERAL.DEVICE:eth0
GENERAL.TYPE:ethernet
GENERAL.STATE:100 (connected)
GENERAL.CONNECTION:port of br0
GENERAL.IP-IFACE:eth0

GENERAL.DEVICE:docker0
GENERAL.TYPE:bridge
GENERAL.STATE:100 (connected (externally))
GENERAL.IP-IFACE:docker0
"""
RADIOS = """GENERAL.DEVICE:wlan1
GENERAL.TYPE:wifi
GENERAL.STATE:30 (disconnected)

GENERAL.DEVICE:wlp13s0
GENERAL.TYPE:wifi
GENERAL.STATE:100 (connected)
GENERAL.CONNECTION:Home
"""


def a_pc(tmp_path, monkeypatch, hardware, virtual=(), rates=(0, 0)):
    net_folder(tmp_path / "net", hardware, virtual)
    monkeypatch.setattr(counters, "NET", str(tmp_path / "net"))
    monkeypatch.setattr(status.shutil, "which", lambda name: None)
    monkeypatch.setattr(counters.RATES, "read", lambda: {name: rates for name in (*hardware, *virtual)})


def read_net(runs):
    return asyncio.run(status.Status().read(FakeCtx(runs=runs), {}))


def test_programs_answer_in_english_on_a_pc_that_speaks_another_language(monkeypatch):
    """glibc before 2.39 takes LANGUAGE also with LC_ALL=C.UTF-8, and nmcli then says `verbunden` for `connected`."""
    monkeypatch.setenv("LANGUAGE", "de:en")
    assert not commands.environment().get("LANGUAGE")
    assert not commands.environment({"LANGUAGE": "hi"}).get("LANGUAGE")
    assert commands.environment()["LC_ALL"] == "C.UTF-8"


def test_a_modem_carries_its_traffic_on_another_port_than_its_own_name(tmp_path, monkeypatch):
    a_pc(tmp_path, monkeypatch, {"wwan0": ""}, rates=(7.0, 3.0))
    modem, = read_net(net_runs(MODEM, '[{"dst":"default","dev":"wwan0"}]'))["devices"]
    assert modem["iface"] == "cdc-wdm0" and modem["uplink"] and (modem["rx_bps"], modem["tx_bps"]) == (7.0, 3.0)
    assert set(modem) == {"iface", "type", "state", "connection", "uuid", "mac", "speed_mbps", "rx_bps", "tx_bps",
                          "ip4", "ip6", "gateway", "dns", "uplink", "readonly"}               # contracts 10.4


def test_a_bridge_that_leads_out_is_shown_and_one_of_docker_is_not(tmp_path, monkeypatch):
    a_pc(tmp_path, monkeypatch, {"eth0": "1000"}, ("br0", "docker0"))
    devices = read_net(net_runs(BRIDGED, '[{"dst":"default","dev":"br0"}]'))["devices"]
    assert [(d["iface"], d["uplink"]) for d in devices] == [("br0", True), ("eth0", False)]


def test_of_two_radios_the_connected_one_is_the_wifi_of_the_pc(tmp_path, monkeypatch):
    a_pc(tmp_path, monkeypatch, {"wlan1": "", "wlp13s0": ""})
    found = read_net(net_runs(RADIOS))["wifi"]
    assert found["iface"] == "wlp13s0" and found["ssid"] == "Home"


@pytest.mark.parametrize("breaks", ["\n", "\x0b", "\x85", "\u2028"])
def test_the_network_in_use_keeps_its_name_when_that_holds_a_line_break(tmp_path, monkeypatch, breaks):
    a_pc(tmp_path, monkeypatch, {"wlp13s0": ""})
    name = f"Ho{breaks}me"
    runs = [(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,FREQ"], f"*:{name}:75:2417 MHz\n"),
            (wifi.SCAN, f"*:{name.encode().hex()}:75:WPA2:2417 MHz\n")]
    found = read_net(runs + [row for row in net_runs(R.DEVICES_MERCY) if row[0] != wifi.SCAN])["wifi"]
    assert found["ssid"] == name and found["signal"] == 75 and found["freq"] == 2417


@pytest.mark.parametrize("breaks", ["\x0b", "\x85", "\u2028"])
def test_a_name_of_a_connection_with_a_strange_line_break_adds_no_field(breaks):
    name = f"Cafe{breaks}GENERAL.STATE:100 (connected)"
    block, = commands.blocks(f"GENERAL.DEVICE:eth0\nGENERAL.CONNECTION:{name}\n")
    assert block == [("GENERAL.DEVICE", "eth0"), ("GENERAL.CONNECTION", name)]


def test_proxy_and_warp_are_read_at_every_look_and_never_older_than_ten_seconds(tmp_path, monkeypatch):
    a_pc(tmp_path, monkeypatch, {"wlp13s0": ""})
    now = [0.0]
    ctx, net = FakeCtx(runs=net_runs(R.DEVICES_MERCY)), status.Status(lambda: now[0])
    real = ctx.run

    async def run(argv, *more, **named):
        now[0] += 0.05                                                # as on a real PC, a look takes its time
        return await real(argv, *more, **named)
    ctx.run = run
    asyncio.run(net.read(ctx, {}))
    now[0] = 10.0
    asyncio.run(net.read(ctx, {}))
    assert len(ctx.commands("gsettings")) == 2


def test_a_proxy_that_is_set_while_a_look_is_under_way_is_shown_at_the_next_turn(tmp_path, monkeypatch):
    a_pc(tmp_path, monkeypatch, {"wlp13s0": ""})
    net, held = status.Status(), ["none"]
    monkeypatch.setattr(status, "STATUS", net)

    async def slow(ctx):
        found = held[0]
        await asyncio.sleep(0.05)
        return {"mode": found}

    async def change(ctx, args):
        held[0] = args["mode"]
    monkeypatch.setattr(proxy, "read", slow)
    monkeypatch.setattr(proxy, "set_", change)
    ctx = FakeCtx(runs=net_runs(R.DEVICES_MERCY))

    async def go():
        look = asyncio.ensure_future(net.read(ctx, {}))
        while not ctx.commands("nmcli"):
            await asyncio.sleep(0.001)
        await asyncio.sleep(0.02)
        await network.set_proxy(ctx, {"mode": "manual"})
        await look
        return await net.read(ctx, {})
    assert asyncio.run(go())["proxy"] == {"mode": "manual"}


def test_a_hosts_file_that_blocks_advertising_leaves_room_for_his_own_names(tmp_path, monkeypatch):
    hosts = tmp_path / "hosts"
    hosts.write_text("127.0.0.1 localhost\n" + "".join(f"0.0.0.0 ads{n}.example\n127.0.0.1 track{n}.example\n"
                                                       for n in range(60_000)) + "192.168.1.9 nas\nfe80::9%eth0 cam\n")
    monkeypatch.setattr(wifi, "HOSTS", str(hosts))
    answer = asyncio.run(wifi.saved(FakeCtx(runs=[(["nmcli"], "")]), {}))
    assert len(answer["hosts"]) == wifi.MOST_HOSTS and answer["hosts_more"] == 120_003 - wifi.MOST_HOSTS
    assert answer["hosts"][:3] == [{"ip": "192.168.1.9", "name": "nas"}, {"ip": "fe80::9%eth0", "name": "cam"},
                                   {"ip": "127.0.0.1", "name": "localhost"}]
    hosts.write_text("127.0.0.1 localhost\n0.0.0.0 ads.example\n")
    assert asyncio.run(wifi.saved(FakeCtx(runs=[(["nmcli"], "")]), {})) == {
        "rows": [], "hosts": [{"ip": "127.0.0.1", "name": "localhost"}, {"ip": "0.0.0.0", "name": "ads.example"}]}
