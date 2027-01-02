"""net.ip.set, .dns.set, .ipv6.set, .mac.set, .autoconnect, .metered: settings of one saved connection.

What can cut the link is first changed in memory only (`modify --temporary`), then used, and written to the disk at
Keep. The undo sets the old values again, so it also works where NetworkManager has forgotten its checkpoint."""
import ipaddress
import re

from vpc.common.protocol import VpcError

from . import nm, nmcli

_V4 = ("ipv4.method", "ipv4.addresses", "ipv4.gateway", "ipv4.dns", "ipv4.ignore-auto-dns", "ipv4.dad-timeout")
_V6 = ("ipv6.method", "ipv6.addresses", "ipv6.gateway", "ipv6.dns", "ipv6.ignore-auto-dns", "ipv6.dns-search")
_MAC = {"802-11-wireless": "802-11-wireless.cloned-mac-address", "802-3-ethernet": "802-3-ethernet.cloned-mac-address"}


def _modify(uuid: str, wanted: dict[str, str], temporary: bool) -> list[str]:
    pairs = [part for pair in wanted.items() for part in pair]
    return ["nmcli", "connection", "modify", *(["--temporary"] if temporary else []), "uuid", uuid, *pairs]


async def _set(rctx, what: str, target, wanted: dict[str, str], old: dict[str, str], anew: bool = False) -> dict:
    """anew: the connection has to be opened again; else its port takes the new values as it runs."""
    open_ = ["nmcli", "-w", "25", "connection", "up", "uuid", target.uuid]
    use = [open_ if anew else ["nmcli", "device", "reapply", target.iface]] if target.active else []
    undo = [open_ if anew else nm.back("again", target.iface, target.uuid)] if target.active else []

    async def apply() -> None:
        for argv in [_modify(target.uuid, wanted, True), *use]:
            await nm.call(rctx, argv, timeout=30)

    async def keep() -> None:
        await nm.call(rctx, _modify(target.uuid, wanted, False))
    before = {name: old[name] for name in wanted}
    return await nm.change(rctx, f"{what} of {target.name}", [target.iface] if target.active else [], apply,
                           [_modify(target.uuid, before, True), *undo], keep=keep)


def _ip(text: str, what: str, version: int | None = 4):
    try:
        found = ipaddress.ip_address(text)
    except ValueError:
        found = None
    if not found or (version and found.version != version) or "%" in text:
        raise VpcError("bad_args", f"{what}: that is no address.")
    if found.is_multicast or found.is_unspecified or (version and found.is_loopback):
        raise VpcError("bad_args", f"{what}: {found} is no address of a device.")
    return found


def _servers(dns: list[str], version: int) -> str:
    return ",".join(str(ip) for ip in (_ip(text, "DNS server", None) for text in dns) if ip.version == version)


def _manual(args: dict) -> dict[str, str]:
    if "address" not in args or "prefix" not in args:
        raise VpcError("bad_args", "An own address needs the address and its prefix.")
    address = _ip(args["address"], "Address")
    net = ipaddress.ip_network(f"{address}/{args['prefix']}", strict=False)
    if net.prefixlen < 31 and address in (net.network_address, net.broadcast_address):
        raise VpcError("bad_args", f"{address} stands for the whole network {net}.")
    gateway = _ip(args["gateway"], "Gateway") if args.get("gateway") else None
    if gateway and (gateway not in net or gateway == address):
        raise VpcError("bad_args", f"The gateway has to be another device in {net}.")
    # dad-timeout: an address that another device has already is not taken, and the change goes back
    return {"ipv4.method": "manual", "ipv4.addresses": f"{address}/{net.prefixlen}",
            "ipv4.gateway": str(gateway or ""), "ipv4.dad-timeout": "3000"}


async def ip(rctx, args: dict, secret: dict) -> dict:
    nm.settled(rctx)
    dns = _servers(args.get("dns") or [], 4)
    if _servers(args.get("dns") or [], 6):
        raise VpcError("bad_args", "Only IPv4 servers here. The page DNS takes both kinds.")
    if args["method"] == "manual":
        wanted = _manual(args)
    elif {"address", "prefix", "gateway"} & set(args):
        raise VpcError("bad_args", "An address that comes by itself cannot be chosen.")
    else:
        wanted = {"ipv4.method": "auto", "ipv4.addresses": "", "ipv4.gateway": "", "ipv4.dad-timeout": "-1"}
    target = await nm.profile(rctx, args["uuid"])
    old = await nm.values(rctx, target.uuid, _V4)
    if args["method"] == "manual":              # the app shows and changes the first address; the others stay
        own = wanted["ipv4.addresses"]
        others = [one.strip() for one in old["ipv4.addresses"].split(",")[1:]]
        wanted["ipv4.addresses"] = ",".join([own, *(one for one in others if one != own)])
    # from automatic to automatic nobody has said anything about his own DNS servers
    if "dns" in args or "manual" in (args["method"], old["ipv4.method"]):
        wanted.update({"ipv4.dns": dns, "ipv4.ignore-auto-dns": "yes" if dns else "no"})
    return await _set(rctx, "Address", target, wanted, old)


async def dns(rctx, args: dict, secret: dict) -> dict:
    nm.settled(rctx)
    given = args.get("dns") or []
    if args["auto"] == bool(given):
        raise VpcError("bad_args", "Either by itself, or one to three servers.")
    target = await nm.profile(rctx, args["uuid"])
    old = await nm.values(rctx, target.uuid, [*_V4, *_V6])
    if args["auto"] and old["ipv4.method"] == "manual":
        raise VpcError("refused", "This connection has an own address, so nobody tells it a DNS server. Name one.")
    first, second, own = _servers(given, 4), _servers(given, 6), "no" if args["auto"] else "yes"
    if first and old["ipv4.method"] not in ("auto", "manual"):  # elsewhere NetworkManager refuses these
        raise VpcError("refused", "IPv4 is off or shared on this connection, so it cannot use that server.")
    wanted = {"ipv4.dns": first, "ipv4.ignore-auto-dns": own}
    if old["ipv6.method"] in ("auto", "dhcp", "manual"):
        wanted.update({"ipv6.dns": second, "ipv6.ignore-auto-dns": own})
    elif second:
        raise VpcError("refused", "IPv6 is off for this connection, so it cannot reach that server.")
    return await _set(rctx, "DNS", target, wanted, old)


async def ipv6(rctx, args: dict, secret: dict) -> dict:
    nm.settled(rctx)
    target = await nm.profile(rctx, args["uuid"])
    wanted, old = {"ipv6.method": args["method"]}, await nm.values(rctx, target.uuid, _V6)
    if args["method"] == "disabled":                            # it takes none of these when it is off
        named = ("ipv6.addresses", "ipv6.gateway", "ipv6.dns", "ipv6.dns-search")
        wanted.update({name: "" for name in named if old[name]})
    return await _set(rctx, "IPv6", target, wanted, old)


async def mac(rctx, args: dict, secret: dict) -> dict:
    nm.settled(rctx)
    new = args["mac"]
    if new not in ("permanent", "random", "stable"):
        # the last bit of the first byte marks a group, never one device
        if not re.fullmatch(r"[0-9A-Fa-f][02468ACEace](:[0-9A-Fa-f]{2}){5}", new) or not int(new.replace(":", ""), 16):
            raise VpcError("bad_args", "permanent, random, stable, or an address as 02:1A:2B:3C:4D:5E.")
        new = new.upper()
    target = await nm.profile(rctx, args["uuid"])
    name = _MAC[target.type]
    return await _set(rctx, "Hardware address", target, {name: new}, await nm.values(rctx, target.uuid, [name]), True)


async def autoconnect(rctx, args: dict, secret: dict) -> dict | None:
    """Not for a VPN: NetworkManager would open it at once. The same happens with a cable that waits in its port, and
    a cable goes before Wi-Fi, so that one case has a way back."""
    nm.settled(rctx)
    target = await nm.profile(rctx, args["uuid"])
    wanted = {"connection.autoconnect": "yes" if args["on"] else "no",
              "connection.autoconnect-priority": str(args["priority"])}
    waiting = [port.iface for port in (await nm.ports(rctx)).values()
               if port.type == "ethernet" and port.state == "disconnected"]

    if not (args["on"] and target.type in nmcli.CABLE and not target.active and waiting):
        return await nm.direct(rctx, _modify(target.uuid, wanted, False))

    async def apply() -> None:
        await nm.call(rctx, _modify(target.uuid, wanted, True))

    async def keep() -> None:
        await nm.call(rctx, _modify(target.uuid, wanted, False))
    old = await nm.values(rctx, target.uuid, list(wanted))
    return await nm.change(rctx, f"Joining {target.name} by itself", waiting, apply,
                           [_modify(target.uuid, old, True), *(nm.back("port", iface, "-") for iface in waiting)],
                           keep=keep)


async def metered(rctx, args: dict, secret: dict) -> None:
    nm.settled(rctx)
    target = await nm.profile(rctx, args["uuid"])
    await nm.direct(rctx, _modify(target.uuid, {"connection.metered": args["value"]}, False))
