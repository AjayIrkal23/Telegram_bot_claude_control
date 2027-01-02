"""The rows of the cable (contracts 10.3, 10.4, 11). nmcli, ip, resolvectl and the kernel are the proof; a change that
needs Keep is kept, and one that is left is measured inside the machine. On a server, which has no NetworkManager, what
goes through it is refused (contracts 29): `on_server`, for wifi.py and vpn.py too. VPN, proxy and hosts stand in vpn.py,
what goes out and comes in in speed.py."""
import base64
import os
from dataclasses import replace

from vpc.tests.machines.case import Case, keep, says, sh, until
from vpc.tests.machines.cases.overview import act, again, kept, refused, told, topic

WIRED = "netplan-wired"
_CONFIG = "nmcli -g {field} connection show {name}"
_NONE = "00000000-0000-0000-0000-000000000000"
_PORTS = "ip -br link; ip -4 -br addr"
_MANY = ["10.0.2.3", "192.0.2.101", "192.0.2.102", "2001:db8::53:1", "2001:db8::53:2", "2001:db8::53:3"]
# every action that goes through nmcli, with arguments that the registry takes
_THROUGH_NM = {
    "net.device.set": {"iface": "ens3", "up": False}, "net.ip.set": {"uuid": _NONE, "method": "auto"},
    "net.dns.set": {"uuid": _NONE, "auto": True}, "net.ipv6.set": {"uuid": _NONE, "method": "auto"},
    "net.mac.set": {"uuid": _NONE, "mac": "02:1A:2B:3C:4D:5E"}, "net.metered": {"uuid": _NONE, "value": "no"},
    "net.autoconnect": {"uuid": _NONE, "on": True, "priority": 0}, "net.wifi.scan": {},
    "net.wifi.connect": {"uuid": _NONE}, "net.wifi.join": {"ssid": "eA", "hidden": False},
    "net.wifi.forget": {"uuid": _NONE}, "net.wifi.share": {"uuid": _NONE}, "net.wifi.radio": {"on": True},
    "net.wifi.off_for": {"minutes": 1}, "net.airplane_for": {"minutes": 1},
    "net.hotspot.start": {"ssid": "vpc-test"}, "net.hotspot.stop": {}, "net.vpn.up": {"uuid": _NONE},
    "net.vpn.down": {"uuid": _NONE}, "net.vpn.delete": {"uuid": _NONE},
    "net.vpn.import": {"kind": "wireguard", "name": "vpctest"},
}


def server(world) -> bool:
    return world.m.column.endswith("-server")


def on_server(cases: dict[str, Case]) -> dict[str, Case]:
    """The same cases; on a server an action through nmcli says that the PC is managed otherwise, and nothing changes."""
    def wrap(action: str, case: Case) -> Case:
        async def do(world):
            if not server(world):
                return await case.do(world)
            before = await sh(world.m, _PORTS)
            return before, await refused(world, action, _THROUGH_NM[action], "not_supported")

        async def proof(world, got):
            if not server(world):
                return await case.proof(world, got)
            before, said = got
            after = await sh(world.m, _PORTS)
            keep(world, "proof.json", {"the app": said, "ports before": before, "after": after})
            says(said, "manages its network with systemd-networkd")
            assert after == before

        async def undo(world):
            if not server(world):
                await case.undo(world)
        return replace(case, do=do, proof=proof, undo=undo if case.undo else None)
    return {row: wrap(row, case) if row in _THROUGH_NM else case for row, case in cases.items()}


async def uuid_of(m, name: str = WIRED) -> str:
    return (await sh(m, f"nmcli -g connection.uuid connection show {name}")).strip()


async def config(world, field: str, name: str = WIRED) -> str:
    return (await sh(world.m, _CONFIG.format(field=field, name=name))).strip()


async def long_ask(world, action: str, args: dict | None = None, seconds: float = 150):
    """An action that takes longer than the page's ten seconds."""
    d = world.d
    d.number += 1
    d.rid = base64.urlsafe_b64encode(os.urandom(9)).decode()
    await d.ws.send_json({"t": "req", "id": d.number, "act": action, "args": args or {}, "rid": d.rid})
    return d._data(await d.wait("res", d.number, seconds))


async def watch_wired(world) -> None:
    """The address of the cable, written down inside the machine once a second."""
    await sh(world.m, "rm -f /tmp/wired.log; setsid -f sh -c 'for i in $(seq 200); do echo \"$(cut -d\" \" -f1 "
                      "/proc/uptime) $(ip -4 -br addr show ens3 | tr -s \" \")\"; sleep 1; done >/tmp/wired.log' "
                      ">/dev/null 2>&1")


async def _device(world):
    """The only cable goes down and nobody keeps it: it comes back after a minute, and the page with it."""
    await watch_wired(world)
    answer = await act(world, "net.device.set", {"iface": "ens3", "up": False})
    return answer


async def _device_proof(world, answer):
    async def back():
        log = (await world.m.run("cat /tmp/wired.log", timeout=30))[1]
        lines = [line.split() for line in log.splitlines() if line.split()]
        gone = next((float(words[0]) for words in lines if "10.0.2." not in " ".join(words)), None)
        return lines if gone and any(float(w[0]) > gone and "10.0.2." in " ".join(w) for w in lines) else None
    lines = await until("the cable comes back by itself", back, 120, 3)
    gone = next(float(w[0]) for w in lines if "10.0.2." not in " ".join(w))
    there = next(float(w[0]) for w in lines if float(w[0]) > gone and "10.0.2." in " ".join(w))
    await again(world)
    keep(world, "proof.json", {"answer": answer, "seconds it was down": round(there - gone, 1),
                               "nmcli": await sh(world.m, "nmcli -t -f DEVICE,STATE device")})
    assert 40 <= there - gone <= 90, f"it came back after {there - gone:.0f} s"


async def _ip_set(world):
    answer = await act(world, "net.ip.set", {"uuid": await uuid_of(world.m), "method": "manual",
                                              "address": "10.0.2.15", "prefix": 24, "gateway": "10.0.2.2"})
    await kept(world, answer)


async def _ip_set_proof(world, _):
    said = await config(world, "ipv4.method,ipv4.addresses,ipv4.gateway")
    keep(world, "nmcli.txt", said)
    assert said.split("\n") == ["manual", "10.0.2.15/24", "10.0.2.2"]


async def _wired_auto(world):
    await sh(world.m, f"nmcli connection modify {WIRED} ipv4.method auto ipv4.addresses '' ipv4.gateway '' "
                      "ipv4.dns '' ipv4.ignore-auto-dns no ipv6.method auto && nmcli device reapply ens3")


async def _dns(world):
    answer = await act(world, "net.dns.set", {"uuid": await uuid_of(world.m), "auto": False, "dns": ["10.0.2.3"]})
    await kept(world, answer)


async def _dns_proof(world, _):
    said = await told(world.m, "resolvectl dns ens3", r"10\.0\.2\.3")
    keep(world, "proof.json", {"resolvectl": said, "saved": await config(world, "ipv4.dns,ipv4.ignore-auto-dns")})


async def _ipv6(world):
    answer = await act(world, "net.ipv6.set", {"uuid": await uuid_of(world.m), "method": "disabled"})
    await kept(world, answer)


async def _ipv6_proof(world, _):
    saved = await config(world, "ipv6.method")
    said = await sh(world.m, "ip -6 addr show dev ens3 scope global")
    keep(world, "proof.json", {"saved": saved, "ip": said})
    assert saved == "disabled" and not said.strip()


async def _mac(world):
    answer = await act(world, "net.mac.set", {"uuid": await uuid_of(world.m), "mac": "02:1A:2B:3C:4D:5E"})
    await kept(world, answer)


async def _mac_proof(world, _):
    said = await told(world.m, "ip -br link show ens3", "02:1a:2b:3c:4d:5e")
    keep(world, "proof.json", {"ip": said, "saved": await config(world, "802-3-ethernet.cloned-mac-address")})


async def _autoconnect(world):
    await act(world, "net.autoconnect", {"uuid": await uuid_of(world.m), "on": False, "priority": 5})


async def _autoconnect_proof(world, _):
    said = await config(world, "connection.autoconnect,connection.autoconnect-priority")
    keep(world, "nmcli.txt", said)
    assert said.split("\n") == ["no", "5"]


async def _autoconnect_back(world):
    await sh(world.m, f"nmcli connection modify {WIRED} connection.autoconnect yes connection.autoconnect-priority 0")


async def _metered(world):
    await act(world, "net.metered", {"uuid": await uuid_of(world.m), "value": "yes"})


async def _metered_proof(world, _):
    said = await config(world, "connection.metered")
    keep(world, "nmcli.txt", said)
    assert said == "yes"


async def _metered_back(world):
    await sh(world.m, f"nmcli connection modify {WIRED} connection.metered unknown")


# --- the topics

def _port(found: dict) -> dict:
    return next(d for d in found["devices"] if d["iface"] == "ens3")


async def _net(world):
    found = await topic(world, "net")
    if not server(world):
        return found, None
    # the image names its server for the whole PC only; then a list of the port's own that resolvectl has to break
    await sh(world.m, f"resolvectl dns ens3 {' '.join(_MANY)}")
    return found, await topic(world, "net")


async def _net_proof(world, got):
    found, long = got
    said = await sh(world.m, ("resolvectl dns; " if server(world) else "nmcli -t -f DEVICE,TYPE,STATE device; ")
                    + "ip -4 -br addr show ens3")
    keep(world, "proof.json", {"the app": found, "with a long list": long, "the system": said})
    ens = _port(found)
    assert ens["ip4"].split("/")[0] in said and ens["state"] == "connected" and ens["uplink"]
    if server(world):                       # read from `ip`: nothing of it can be changed
        assert all(d["readonly"] for d in found["devices"]) and found["wifi"] is None, found
        assert ens["dns"] and f"Global: {' '.join(ens['dns'])}\n" in said, ens
        assert _port(long)["dns"] == _MANY, long
    else:
        assert {d["iface"] for d in found["devices"]} >= {"ens3", "wlan0"}


async def _net_back(world):
    if server(world):
        await sh(world.m, "resolvectl revert ens3")


async def _net_saved(world):
    return await topic(world, "net_saved")


async def _net_saved_proof(world, found):
    said = "" if server(world) else await sh(world.m, "nmcli -t -f NAME connection show")
    hosts = await sh(world.m, "cat /etc/hosts")
    keep(world, "proof.json", {"the app": found, "nmcli": said, "/etc/hosts": hosts})
    if server(world):
        assert found["rows"] == [], found
    else:
        assert {row["name"] for row in found["rows"]} <= set(said.split()) and WIRED in said
    assert found["hosts"] and {h["ip"] for h in found["hosts"]} <= set(hosts.split())


CASES = on_server({
    "net.device.set": Case(_device, _device_proof),
    "net.ip.set": Case(_ip_set, _ip_set_proof, _wired_auto), "net.dns.set": Case(_dns, _dns_proof, _wired_auto),
    "net.ipv6.set": Case(_ipv6, _ipv6_proof, _wired_auto), "net.mac.set": Case(_mac, _mac_proof, breaks=True),
    "net.autoconnect": Case(_autoconnect, _autoconnect_proof, _autoconnect_back),
    "net.metered": Case(_metered, _metered_proof, _metered_back),
    "topic.net": Case(_net, _net_proof, _net_back), "topic.net_saved": Case(_net_saved, _net_saved_proof),
})
