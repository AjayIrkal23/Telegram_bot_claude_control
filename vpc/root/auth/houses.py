"""Where a visitor comes from, as the server in between says it: enough to share out places so that strangers cannot
take all of them, never a proof of anything."""
import ipaddress

MONTH, DAY = 30 * 86400, 86400
KEPT = 10                               # of each device, the last ones


def house(addr: str) -> str:
    """The address without its port; of IPv6 the network, because one visitor has all of its addresses. "" for what is
    no address."""
    if addr.startswith("["):
        addr = addr[1:].partition("]")[0]
    elif addr.count(":") == 1:
        addr = addr.partition(":")[0]
    try:
        ip = ipaddress.ip_address(addr.partition("%")[0])
    except ValueError:
        return ""
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return str(ip) if ip.version == 4 else str(ipaddress.ip_network((ip, 64), strict=False))


def add(entry: dict, addr: str, now: float) -> None:
    """Notes in the entry of a device that it has come from there now."""
    if here := house(addr):
        found = {name: when for name, when in entry.get("houses", {}).items() if now - when < MONTH} | {here: now}
        entry["houses"] = dict(sorted(found.items(), key=lambda item: item[1])[-KEPT:])


def lately(devices, now: float) -> set[str]:
    """From where a paired device has logged in during the last 30 days."""
    return {name for entry in devices for name, when in entry.get("houses", {}).items() if now - when < MONTH}


def same_as_phone(devices, addr: str, now: float) -> bool | None:
    """Whether one of his phones is there. None when nobody knows: no address, no phone was here for a day, or one came
    by IPv4 and the other by IPv6, as two devices of one home may."""
    here, phones = house(addr), set()
    for entry in devices:
        if entry["phone"] and entry.get("houses"):
            name, when = max(entry["houses"].items(), key=lambda item: item[1])
            if now - when < DAY and (":" in name) == (":" in here):
                phones.add(name)
    return here in phones if here and phones else None
