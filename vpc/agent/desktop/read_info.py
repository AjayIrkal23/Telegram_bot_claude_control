"""Readers of the rows that only say something: the page About, the online accounts and what only the PC itself can
do."""
import asyncio
import platform
import re
from pathlib import Path

from .. import env as programs
from ..system import identity
from . import probe
from .read import Look

DMI = Path("/sys/class/dmi/id")


def _about_files() -> dict:
    def read(name):
        try:
            return (DMI / name).read_text().strip()
        except OSError:
            return ""
    return {"model": " ".join(filter(None, (read("sys_vendor"), read("product_name")))),
            "firmware": " ".join(filter(None, (read("bios_version"), read("bios_date"))))}


async def about(look: Look, row, got: list) -> dict:
    what = row.arg
    facts = await look.once("identity", lambda: identity.read(look.ctx, {}))
    files = await look.once("dmi", lambda: asyncio.to_thread(_about_files))
    if what == "gnome":
        out = await probe.output(look.ctx, ["gnome-shell", "--version"])
        value = (out or "").removeprefix("GNOME Shell ").strip()
    elif what == "session":
        value = {"wayland": "Wayland", "x11": "X11"}.get(look.env.get("XDG_SESSION_TYPE", ""), "Nobody is logged in")
    else:
        value = {"os": facts["os"] or programs.os_name(), "kernel": facts["kernel"] or platform.release(),
                 "cpu": facts["cpu"], "memory": f"{facts['ram_total'] / 1024 ** 3:.0f} GB",
                 "gpu": ", ".join(facts["gpus"]), "model": files["model"], "firmware": files["firmware"]}[what]
    return {"value": value} if value else {"absent": "It cannot be read."}


async def accounts(look: Look, row, got: list) -> dict:
    data = await probe.reply(look.ctx, ["busctl", "--user", "--json=short", "call", "org.gnome.OnlineAccounts",
                                        "/org/gnome/OnlineAccounts", "org.freedesktop.DBus.ObjectManager",
                                        "GetManagedObjects"], look.env)
    if data is None:
        return {"absent": f"{look.pc} has no online accounts service."}
    found = []
    for interfaces in data[0].values():
        account = interfaces.get("org.gnome.OnlineAccounts.Account")
        if account:
            found.append(f"{account['ProviderName']['data']}: {account['PresentationIdentity']['data']}")
    return {"value": ", ".join(found) or "None"}


async def fixed(look: Look, row, got: list) -> dict:
    return {"value": row.arg}


async def login_layout(look: Look, row, got: list) -> dict:
    out = await probe.output(look.ctx, ["localectl", "status"])
    found = re.search(r"X11 Layout:\s*(\S+)", out or "")
    return {"value": found[1] if found else "us"}


async def touchpad(look: Look, row, got: list) -> dict:
    try:
        devices = await asyncio.to_thread(Path("/proc/bus/input/devices").read_text)
    except OSError:
        devices = ""
    if re.search(r'Name="[^"]*touchpad', devices, re.I):
        return {"value": "Set it in a window on the PC: use the live screen."}
    return {"value": f"{look.pc} has no touchpad."}


READERS = {"about": about, "accounts": accounts, "fixed": fixed, "login_layout": login_layout, "touchpad": touchpad}
