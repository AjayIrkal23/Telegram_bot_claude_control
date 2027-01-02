"""The topics `net`, `wifi` and `net_saved` from recorded outputs of both PCs."""
import asyncio
import os
import types

import pytest
from vpc.agent.network import counters, status, wifi
from vpc.tests.data.net_dev import recorded as R
from vpc.tests.data.net_dev.fakes import FakeCtx, net_folder

UUID = "11111111-1111-1111-1111-111111111111"


@pytest.fixture
def ports(tmp_path, monkeypatch):
    """/sys/class/net of a PC."""
    def make(hardware: dict, virtual=()):
        net_folder(tmp_path, hardware, virtual)
        monkeypatch.setattr(counters, "NET", str(tmp_path))
        monkeypatch.setattr(counters, "RATES", counters.sampler(iter(range(100)).__next__, lambda s: None))
    return make


MODE = ["nmcli", "-t", "-f", "802-11-wireless.mode,802-11-wireless.ssid"]


def net_runs(devices, routes=R.ROUTE4):
    return [(["nmcli", "-t", "-f", "GENERAL,IP4,IP6", "device", "show"], devices),
            (["nmcli", "-t", "-f", "CONNECTIVITY,WIFI-HW,WIFI", "general", "status"], "full:enabled:enabled\n"),
            (["ip", "-j", "route", "show", "default"], routes), (["ip", "-j", "-6"], "[]"),
            (wifi.SCAN, R.SCAN), (["iw", "dev"], R.IW_LINK),
            (MODE, "802-11-wireless.mode:infrastructure\n"), (["gsettings", "list-recursively"], R.GSETTINGS)]


def read_net(runs):
    return asyncio.run(status.Status().read(FakeCtx(runs=runs), {}))


def test_net_of_mercy_has_its_wifi_and_its_empty_cable_but_no_docker_port(ports, monkeypatch):
    monkeypatch.setattr(status.shutil, "which", lambda name: None)
    ports({"wlp13s0": "", "enp12s0": "-1"}, ("docker0", "lo", "veth1e6b037"))
    data = read_net(net_runs(R.DEVICES_MERCY))
    assert [d["iface"] for d in data["devices"]] == ["wlp13s0", "enp12s0"]
    wlan, cable = data["devices"]
    assert wlan == wlan | {"state": "connected", "connection": "Home", "uuid": UUID, "mac": "AA:BB:CC:00:00:01",
                           "ip4": "192.168.29.12/24", "ip6": "2405:201:d011:f07f::5/64", "gateway": "192.168.29.1",
                           "dns": ["192.168.29.1", "2405:201:d011:f07f::c0a8:1d01"], "uplink": True,
                           "speed_mbps": None, "readonly": False}
    assert cable["state"] == "unavailable" and not cable["uplink"] and cable["ip4"] is None
    assert data["wifi"] == {"enabled": True, "iface": "wlp13s0", "ssid": "Home", "signal": 75, "bitrate": 39.0,
                            "freq": 2417}
    assert data["connectivity"] == "full" and data["warp"] is None and data["hotspot"]["active"] is False
    assert data["proxy"] == {"mode": "manual", "http": "proxy.lan:3128", "https": "", "socks": "", "url": ""}
    assert wlan["rx_bps"] == 0 and wlan["tx_bps"] == 0


def test_programs_run_again_only_after_a_change_or_ten_seconds_while_the_rates_stay_fresh(ports, monkeypatch):
    monkeypatch.setattr(status.shutil, "which", lambda name: None)
    ports({"wlp13s0": "", "enp12s0": "-1"})
    seen, now = [("same",)], [0.0]
    monkeypatch.setattr(status, "look_for_change", lambda: seen[0])
    ctx = FakeCtx(runs=net_runs(R.DEVICES_MERCY))
    net = status.Status(lambda: now[0])

    def read():
        before = len(ctx.ran)
        data = asyncio.run(net.read(ctx, {}))
        return data, len(ctx.ran) - before

    first, started = read()
    assert started > 4
    rx = counters.NET + "/wlp13s0/statistics/rx_bytes"
    with open(rx, "w", encoding="utf-8") as file:
        file.write("3000\n")
    now[0] = 2.0
    second, started = read()
    assert started == 0 and second["devices"][0]["rx_bps"] > 0 == first["devices"][0]["rx_bps"]
    now[0], seen[0] = 4.0, ("a cable was plugged in",)
    assert read()[1] > 4
    now[0] = 12.0
    assert read()[1] == 0                                       # eight seconds since the last look
    now[0] = 14.0
    assert read()[1] > 4
    net.forget()                                                # net.proxy.set
    assert read()[1] > 4


def test_the_print_of_the_network_changes_with_a_link_a_route_or_a_name_server(ports, tmp_path, monkeypatch):
    ports({"eth0": "1000"})
    route, resolved = tmp_path / "route", tmp_path / "resolv.conf"
    route.write_text("a")
    resolved.write_text("x")
    monkeypatch.setattr(status, "WATCHED", (str(route),))
    monkeypatch.setattr(status, "RESOLVED", str(resolved))
    state = tmp_path / "eth0" / "operstate"
    state.write_text("up")
    first = status.look_for_change()
    assert status.look_for_change() == first
    state.write_text("down")
    second = status.look_for_change()
    route.write_text("b")
    third = status.look_for_change()
    os.utime(resolved, ns=(1, 1))
    assert len({first, second, third, status.look_for_change()}) == 4


def test_net_of_girni_has_one_cable_and_no_wifi(ports, monkeypatch):
    monkeypatch.setattr(status.shutil, "which", lambda name: None)
    ports({"eth0": "1000"}, ("br-42fc", "vethaaaa"))
    runs = [(wifi.SCAN, 1, "", "no"), *net_runs(R.DEVICES_GIRNI, '[{"dst":"default","dev":"eth0"}]')]
    data = read_net(runs)
    assert [d["iface"] for d in data["devices"]] == ["eth0"] and data["wifi"] is None
    assert data["devices"][0]["speed_mbps"] == 1000 and data["devices"][0]["ip4"] == "192.168.29.133/24"


def test_warp_is_what_its_own_program_says(ports, monkeypatch):
    monkeypatch.setattr(status.shutil, "which", lambda name: "/usr/bin/warp-cli")
    ports({"wlp13s0": ""})
    said = '{"status": "Disconnected", "reason": "Manual"}'
    runs = net_runs(R.DEVICES_MERCY) + [(["warp-cli", "-j", "status"], said)]
    assert read_net(runs)["warp"] == "disconnected"


def test_a_change_that_waits_for_keep_is_looked_at_every_time_and_once_more_when_it_ends(ports, monkeypatch):
    """net.warp is vpc-root's and changes no link or route by itself: without this its switch showed the old state for ten seconds."""
    monkeypatch.setattr(status.shutil, "which", lambda name: "/usr/bin/warp-cli")
    monkeypatch.setattr(status, "look_for_change", lambda: ("same",))
    ports({"wlp13s0": ""})
    ctx = FakeCtx(runs=net_runs(R.DEVICES_MERCY) + [(["warp-cli", "-j", "status"], '{"status": "Disconnected"}')])
    net, waits = status.Status(lambda: 0.0), [False]                        # no time passes
    ctx.app.changes = types.SimpleNamespace(busy=lambda: waits[0])

    def warp(says=None):
        if says:
            ctx.runs[-1] = (["warp-cli", "-j", "status"], '{"status": "%s"}' % says)
        return asyncio.run(net.read(ctx, {}))["warp"]

    assert warp() == "disconnected"
    waits[0] = True                                                         # switched on, and it waits for Keep
    assert warp("Connecting") == "connecting" and warp("Connected") == "connected"
    waits[0] = False                                                        # nobody kept it: it went back
    assert warp("Disconnected") == "disconnected"
    before = len(ctx.ran)
    assert warp() == "disconnected" and len(ctx.ran) == before              # and is kept again as before


def test_a_hotspot_is_said_when_the_card_is_one(ports, monkeypatch):
    monkeypatch.setattr(status.shutil, "which", lambda name: None)
    ports({"wlp13s0": ""})
    runs = [row for row in net_runs(R.DEVICES_MERCY) if row[0] != MODE]
    runs.append((MODE, "802-11-wireless.mode:ap\n802-11-wireless.ssid:vpc net\n"))
    assert read_net(runs)["hotspot"] == {"active": True, "ssid": "vpc net"}


SAVED = [(["nmcli", "-t", "-f", "UUID,TYPE,ACTIVE,DEVICE,AUTOCONNECT,NAME"], R.PROFILES),
         (["nmcli", "-t", "-f", ",".join(wifi.FIELDS)], R.VALUES),
         (wifi.SCAN, R.SCAN)]


def test_saved_connections_and_hosts_and_nothing_about_passwords(tmp_path, monkeypatch):
    hosts = tmp_path / "hosts"
    hosts.write_text("127.0.0.1 localhost\n192.168.1.9 nas nas.lan  # the NAS\n\n# comment\n")
    monkeypatch.setattr(wifi, "HOSTS", str(hosts))
    ctx = FakeCtx(runs=SAVED)
    data = asyncio.run(wifi.saved(ctx, {}))
    rows = {r["name"]: r for r in data["rows"]}
    assert set(rows) == {"Home", "<img src=x> :caf\\e", "Wired connection 1", "office"}      # no bridge
    assert rows["Home"] == rows["Home"] | {"type": "wifi", "active": True, "device": "wlp13s0", "autoconnect": True,
                                           "metered": "unknown", "priority": 0, "mac": ""}
    wired = rows["Wired connection 1"]
    assert wired["ipv4"] == {"method": "manual", "dns": ["8.8.8.8", "1.1.1.1"], "auto_dns": False,
                             "address": "192.168.1.17", "prefix": 24, "gateway": "192.168.1.1"}
    assert wired["ipv6"] == {"method": "disabled"} and wired["priority"] == -999 and wired["type"] == "ethernet"
    assert rows["<img src=x> :caf\\e"]["mac"] == "random" and rows["office"]["type"] == "wireguard"
    assert data["hosts"] == [{"ip": "127.0.0.1", "name": "localhost"}, {"ip": "192.168.1.9", "name": "nas"},
                             {"ip": "192.168.1.9", "name": "nas.lan"}]
    asked = " ".join(" ".join(argv) for argv in ctx.ran)
    assert "-s" not in asked.split() and "security" not in asked and "psk" not in asked


def test_the_networks_in_reach_are_one_row_a_name_with_hostile_names_as_text():
    rows = asyncio.run(wifi.wifi(FakeCtx(runs=SAVED), {}))["rows"]
    names = [r["ssid"] for r in rows]
    assert names == ["Home", "<img src=x> :caf\\e", "Open", "Noth�"]      # the one in use first, no hidden one
    home = rows[0]
    assert home["active"] and home["signal"] == 75 and home["freq"] == 2417        # the one in use, not the strongest
    assert home["saved_uuid"] == UUID and home["ssid_b64"] == "SG9tZQ"
    assert rows[1]["saved_uuid"] == "33333333-3333-3333-3333-333333333333" and rows[1]["security"] == "WPA2 WPA3"
    assert rows[2]["security"] == "" and rows[2]["saved_uuid"] is None and rows[3]["security"] == ""
    assert rows[3]["ssid_b64"] == "Tm90aP8"                 # a name that is no UTF-8 goes back to the PC as its bytes


def test_the_scan_list_never_makes_nmcli_look_for_networks():
    assert wifi.SCAN[-2:] == ["--rescan", "no"]
