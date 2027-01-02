"""What the cases of the desktop share on the test machines: a command in the environment of the logged-in session,
and the window of vpc/tests/data/screen/probe_window.py that writes down what reaches it."""
import json
from pathlib import Path

from vpc.tests.machines.case import sh, until
from vpc.tests.machines.machine import USER

PROBE = Path(__file__).resolve().parents[1] / "screen/probe_window.py"
LOG = "/tmp/vpc-probe.log"
# the agent reads the same variables from the user's systemd (vpc/agent/env.py)
SEAT = ('export $(systemctl --user show-environment | grep -E '
        '"^(DISPLAY|WAYLAND_DISPLAY|XAUTHORITY|XDG_CURRENT_DESKTOP|XDG_SESSION_TYPE)=");\n')


async def seat(world, command: str, timeout: float = 60) -> str:
    return await sh(world.m, SEAT + command, USER, timeout)


async def seen(world) -> list[dict]:
    text = await seat(world, f"cat {LOG} 2>/dev/null; true")
    return [json.loads(line) for line in text.splitlines() if line.startswith("{")]


async def open_probe(world, title: str = "vpc probe") -> None:
    """The window is there and shown before this returns."""
    await world.m.put(PROBE, "/tmp/vpc-probe.py")
    await seat(world, f"rm -f {LOG}; setsid -f /usr/bin/python3 /tmp/vpc-probe.py {LOG} '{title}' "
                      ">/tmp/vpc-probe.out 2>&1 </dev/null")

    async def ready():
        return any(one["ev"] == "ready" for one in await seen(world))
    await until("the probe window", ready, 30, 1)


async def close_probe(world) -> None:
    await seat(world, "pkill -f '[v]pc-probe.py'; true")


async def has(world, what: str, test, seconds: float = 15) -> list[dict]:
    """The events, once one of them passes."""
    async def found():
        events = await seen(world)
        return events if any(test(one) for one in events) else None
    try:
        return await until(what, found, seconds, 0.5)
    except AssertionError:
        raise AssertionError(f"{what}: the window saw {(await seen(world))[-12:]}") from None


def texts(events: list[dict]) -> str:
    """What stands in the window's text field now."""
    return next((one["text"] for one in reversed(events) if one["ev"] == "text"), "")
