"""`net.ping` and `net.public_ip`: whether something answers, and the address this PC has on the internet."""
import ipaddress
import re

import httpx

from ..context import VpcError
from . import commands, speed

_HOST = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,252}|[0-9a-fA-F:]*:[0-9a-fA-F:.]*(%[A-Za-z0-9._-]{1,15})?")
_COUNTS = re.compile(r"(\d+) packets transmitted, (\d+) received.*?([\d.]+)% packet loss")
_TIMES = re.compile(r"rtt min/avg/max/mdev = ([\d.]+)/([\d.]+)/([\d.]+)/")


def parse_ping(text: str) -> dict:
    counts = _COUNTS.search(text)
    if not counts:
        raise VpcError("failed", "The ping did not say what happened.")
    times = _TIMES.search(text)
    return {"sent": int(counts[1]), "received": int(counts[2]), "loss_pct": float(counts[3]),
            "min_ms": float(times[1]) if times else None, "avg_ms": float(times[2]) if times else None,
            "max_ms": float(times[3]) if times else None}


async def pinged(ctx, host: str, count: int = 5) -> dict:
    """rc 1: nothing came back, which is an answer too. rc 2: the name is not known."""
    if not _HOST.fullmatch(host):
        raise VpcError("bad_args", "A name or an address.")
    argv = ["ping", "-n", "-c", str(count), "-i", "0.2", "-W", "1", "--", host]
    return parse_ping(await commands.out(ctx, argv, timeout=count + 10, ok=(0, 1)))


async def ping(ctx, args: dict) -> dict:
    return {"host": args["host"], **await pinged(ctx, args["host"])}


async def public_ip(ctx, args: dict) -> dict:
    try:
        async with speed.client() as line:
            answer = await line.get(f"{speed.BASE}/cdn-cgi/trace", timeout=8)
        found = dict(row.split("=", 1) for row in answer.text.splitlines() if "=" in row)
        address = str(ipaddress.ip_address(found["ip"]))
    except (httpx.HTTPError, ValueError, KeyError) as error:
        raise VpcError("failed", "The internet does not say which address this PC has.") from error
    return {"ip": address, "country": found.get("loc") or None, "colo": found.get("colo") or None}
