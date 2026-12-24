"""The counters of the network ports, from /sys. A port that has a `device` folder is hardware: no lo, no Docker
bridge, no veth."""
import os
from pathlib import Path

from ..system.sampler import Sampler

NET = "/sys/class/net"


def _text(path: str) -> str:
    try:
        return Path(path).read_text().strip()
    except (OSError, ValueError):
        return ""


def names() -> list[str]:
    try:
        return sorted(os.listdir(NET))
    except OSError:
        return []


def hardware() -> list[str]:
    return [name for name in names() if os.path.exists(f"{NET}/{name}/device")]


def wireless() -> list[str]:
    return [n for n in names() if os.path.exists(f"{NET}/{n}/wireless") or os.path.exists(f"{NET}/{n}/phy80211")]


def counters(of: list[str] | None = None) -> dict[str, tuple[int, int]]:
    """iface -> (received, sent) in bytes, of hardware ports or of the given ones."""
    found = {}
    for name in hardware() if of is None else of:
        rx, tx = _text(f"{NET}/{name}/statistics/rx_bytes"), _text(f"{NET}/{name}/statistics/tx_bytes")
        if rx.isdigit() and tx.isdigit():
            found[name] = (int(rx), int(tx))
    return found


def state(iface: str) -> str:
    return _text(f"{NET}/{iface}/operstate")


def speed_mbps(iface: str) -> int | None:
    """What a cable negotiated. Wi-Fi and a port without a link say nothing."""
    text = _text(f"{NET}/{iface}/speed")
    return int(text) if text.isdigit() and int(text) > 0 else None


def _rates(before: dict, now: dict, seconds: float) -> dict:
    return {name: (max(rx - before[name][0], 0) / seconds, max(tx - before[name][1], 0) / seconds)
            for name, (rx, tx) in now.items() if name in before}


def sampler(clock=None, sleep=None) -> Sampler:
    take = lambda: counters(names())                                        # noqa: E731
    return Sampler(take, _rates, **({"clock": clock, "sleep": sleep} if clock else {}))


RATES = sampler()
