"""The rows of VPN, proxy and the hosts file (contracts 10.3, 11): WireGuard made at the PC or imported from the page;
nmcli, gsettings and getent are the proof."""
import base64

from vpc.tests.machines.case import Case, keep, says, sh
from vpc.tests.machines.cases.network import on_server, uuid_of
from vpc.tests.machines.cases.overview import SERVER, act, again, kept, secret_act, told
from vpc.tests.machines.cases.packages import never
from vpc.tests.machines.machine import USER

_WIREGUARD = ("printf '[Interface]\\nPrivateKey = %s\\nAddress = 10.88.0.2/24\\n[Peer]\\nPublicKey = %s\\n"
              "AllowedIPs = 10.88.0.0/24\\nEndpoint = 127.0.0.1:51820\\n' \"$(wg genkey)\" \"$(wg genkey | wg pubkey)\"")
_ACTIVE = "nmcli -t -f NAME,TYPE connection show --active | grep wireguard || echo off"


async def _there(world) -> str:
    """A VPN that is saved and off, made at the PC."""
    await sh(world.m, f"{_WIREGUARD} >/root/vpctest.conf && nmcli connection import type wireguard file "
                      "/root/vpctest.conf && nmcli connection modify vpctest connection.autoconnect no && "
                      "nmcli connection down vpctest")
    return await uuid_of(world.m, "vpctest")


async def _gone(world):
    await sh(world.m, "nmcli connection delete vpctest >/dev/null 2>&1; true")


async def _import(world):
    data = (await sh(world.m, _WIREGUARD)).encode()
    answer = await secret_act(world, "net.vpn.import", {"kind": "wireguard", "name": "vpctest"},
                              {"file": base64.urlsafe_b64encode(data).decode().rstrip("=")})
    await kept(world, answer)


async def _import_proof(world, _):
    said = await sh(world.m, "nmcli -t -f NAME,TYPE connection show; " + _ACTIVE)
    keep(world, "nmcli.txt", said)
    says(said, "vpctest:wireguard")
    says(said, "off$")


async def _up(world):
    await kept(world, await act(world, "net.vpn.up", {"uuid": await _there(world)}))


async def _up_proof(world, _):
    keep(world, "nmcli.txt", await told(world.m, _ACTIVE, "^vpctest:wireguard"))


async def _down(world):
    uuid = await _there(world)
    await sh(world.m, "nmcli connection up vpctest")
    await kept(world, await act(world, "net.vpn.down", {"uuid": uuid}))


async def _down_proof(world, _):
    keep(world, "nmcli.txt", await told(world.m, _ACTIVE, "^off"))


async def _delete(world):
    await act(world, "net.vpn.delete", {"uuid": await _there(world)})


async def _delete_proof(world, _):
    keep(world, "nmcli.txt", await told(world.m, "nmcli -t -f NAME connection show | grep -c vpctest || true", "^0"))


_PROXY = "gsettings get org.gnome.system.proxy mode; gsettings get org.gnome.system.proxy.http host"


async def _proxy(world):
    await act(world, "net.proxy.set", {"mode": "manual", "http": "10.0.2.2:3128"})


async def _proxy_proof(world, _):
    keep(world, "gsettings.txt", await told(world.m, _PROXY, r"'manual'\s+'10\.0\.2\.2'", USER))


async def _proxy_back(world):
    await sh(world.m, "gsettings reset-recursively org.gnome.system.proxy; "
                      "gsettings reset-recursively org.gnome.system.proxy.http", USER)


_ADDED = "getent hosts vpc-test-host || echo none"


async def _hosts(world):
    await kept(world, await act(world, "net.hosts.set", {"add": ["10.9.9.9 vpc-test-host"]}))
    there = await sh(world.m, _ADDED)
    await again(world)
    await kept(world, await act(world, "net.hosts.set", {"remove": ["10.9.9.9 vpc-test-host"]}))
    return there


async def _hosts_proof(world, there):
    after = await told(world.m, _ADDED, "^none")
    keep(world, "proof.json", {"after adding": there, "after removing": after})
    says(there, r"^10\.9\.9\.9\s+vpc-test-host")


CASES = on_server({
    "net.vpn.import": Case(_import, _import_proof, _gone), "net.vpn.up": Case(_up, _up_proof, _gone),
    "net.vpn.down": Case(_down, _down_proof, _gone), "net.vpn.delete": Case(_delete, _delete_proof),
    "net.warp": never("there is no account of Cloudflare WARP in a test machine"),
    "net.proxy.set": Case(_proxy, _proxy_proof, _proxy_back, dict(SERVER)),
    "net.hosts.set": Case(_hosts, _hosts_proof),
})
