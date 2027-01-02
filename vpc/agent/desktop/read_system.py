"""Readers of the rows whose value GSettings does not hold alone: services of the desktop and the system, and what this
PC can or must not do. Which of it applies is decided by what exists here and by `shared`, never by a name."""
import asyncio
import datetime
import os
import re

from . import gs, probe
from .read import Look, generic, ok, options
from .row import key

COLOR = ("org.gnome.SettingsDaemon.Color", "/org/gnome/SettingsDaemon/Color", "org.gnome.SettingsDaemon.Color")
ACCOUNTS = ("org.freedesktop.Accounts", "org.freedesktop.Accounts.User")
SERVER_CLOCK = "A server keeps its time zone."
# fwupd's HSI level 0 to 3 and above, in the words of GNOME's own page rather than its code
PROTECTION = ("Hardly any", "Minimal", "Basic", "Extended")
SYSTEMD = "/run/systemd/system"                 # there while systemd runs the PC


def user_path(ctx) -> str:
    return f"/org/freedesktop/Accounts/User{os.getuid()}"


async def frac(look: Look, row, got: list) -> dict:
    session = look.env.get("XDG_SESSION_TYPE")
    if session == "wayland":
        return {"absent": f"{look.pc} runs Wayland, which needs no such switch."}
    if session != "x11":
        return {"absent": f"Nobody is logged in at {look.pc}."}
    return {"value": "x11-randr-fractional-scaling" in ok(got)[0]["value"]}


async def xwayland(look: Look, row, got: list) -> dict:
    return {"value": ok(got)[0]["value"] == 0.0}


async def night_pause(look: Look, row, got: list) -> dict:
    value = await probe.bus(look.ctx, *COLOR, "DisabledUntilTomorrow", look.env)
    return {"value": value} if isinstance(value, bool) else {"absent": f"Nobody is logged in at {look.pc}."}


async def brightness(look: Look, row, got: list) -> dict | None:
    return None if probe.installed("ddcutil") else {"value": "Needs ddcutil, which is not installed."}


async def power_mode(look: Look, row, got: list) -> dict:
    where = ("net.hadess.PowerProfiles", "/net/hadess/PowerProfiles", "net.hadess.PowerProfiles")
    active, profiles = await asyncio.gather(probe.bus(look.ctx, *where, "ActiveProfile"),
                                            probe.bus(look.ctx, *where, "Profiles"))
    if not active or not profiles:
        return {"absent": f"{look.pc} has no power modes."}
    names = {"performance": "Performance", "balanced": "Balanced", "power-saver": "Power saver"}
    return {"value": active, "options": options((p["Profile"]["data"], names.get(p["Profile"]["data"],
                                                p["Profile"]["data"])) for p in profiles)}


async def suspend(look: Look, row, got: list) -> dict:
    if look.shared:
        return {"absent": f"{look.pc} must stay on."}
    if await probe.unit_enabled(look.ctx, "suspend.target") == "masked":
        return {"absent": f"Suspend is switched off on {look.pc}."}
    return generic(row, got)


async def history(look: Look, row, got: list) -> dict:
    return {}


async def housekeeping(look: Look, row, got: list) -> dict:
    # GNOME never deletes temporary files where systemd runs (that is systemd's work there): no button that does nothing
    if row.arg == "RemoveTempFiles" and os.path.exists(SYSTEMD):
        return {"absent": f"{look.pc} clears its temporary files by itself."}
    there = await probe.reply(look.ctx, ["busctl", "--user", "--json=short", "call", "org.freedesktop.DBus",
                                         "/org/freedesktop/DBus", "org.freedesktop.DBus", "NameHasOwner", "s",
                                         "org.gnome.SettingsDaemon.Housekeeping"], look.env)
    return {} if there and there[0] else {"absent": f"Nobody is logged in at {look.pc}."}


async def report(look: Look, row, got: list) -> dict:
    where = ("com.ubuntu.WhoopsiePreferences", "/com/ubuntu/WhoopsiePreferences", "com.ubuntu.WhoopsiePreferences")
    sends, by_itself = await asyncio.gather(probe.bus(look.ctx, *where, "ReportCrashes"),
                                            probe.bus(look.ctx, *where, "AutomaticallyReportCrashes"))
    if sends is None:
        return {"absent": f"{look.pc} does not report errors."}
    return {"value": "auto" if by_itself else "ask" if sends else "never"}


async def insights(look: Look, row, got: list) -> dict | None:
    if not probe.installed("ubuntu-insights"):
        return None
    out = await probe.output(look.ctx, ["ubuntu-insights", "consent"], look.env)
    return {"value": bool(out and re.search(r"linux: true", out))}


async def connectivity(look: Look, row, got: list) -> dict:
    where = ("org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager", "org.freedesktop.NetworkManager")
    there, on = await asyncio.gather(probe.bus(look.ctx, *where, "ConnectivityCheckAvailable"),
                                     probe.bus(look.ctx, *where, "ConnectivityCheckEnabled"))
    return {"value": on} if there else {"absent": f"{look.pc} cannot check the internet this way."}


async def security(look: Look, row, got: list) -> dict | None:
    # The property, not `fwupdmgr security`: that one refuses without --force on fwupd 1.7 (Ubuntu 22.04).
    said = await probe.bus(look.ctx, "org.freedesktop.fwupd", "/", "org.freedesktop.fwupd", "HostSecurityId")
    found = re.match(r"HSI:(\d)([!+]*)", str(said or ""))
    if not found:
        return None
    level, warns = int(found[1]), ", with warnings" if "!" in found[2] else ""
    return {"value": f"{PROTECTION[min(level, 3)]} protection (level {level}){warns}"}


async def forward(look: Look, row, got: list) -> dict:
    if look.shared:
        return {"absent": f"Colleagues use {look.pc}, whose messages would go with yours."}
    return {"value": bool(look.ctx.prefs.get("notify.forward"))}


async def _locales(look: Look) -> list:
    out = await look.once("locales", lambda: probe.output(look.ctx, ["locale", "-a"]))
    return [(one, one.replace(".utf8", "")) for one in (out or "").split() if one.endswith(".utf8")]


async def _locale(look: Look, value: str, nothing: str) -> dict:
    """The view of a row whose value is one of the locales; `en_US`, `en_US.UTF-8` and `en_US.utf8` are the same one."""
    found = await _locales(look)
    codes = [code for code, _ in found]
    value = next((one for one in (value.replace("UTF-8", "utf8"), f"{value}.utf8") if one in codes), value)
    return {"value": value, "options": options(found if value in codes else [(value, value or nothing), *found])}


async def formats(look: Look, row, got: list) -> dict:
    return await _locale(look, ok(got)[0]["value"], "Like the language")


async def language(look: Look, row, got: list) -> dict:
    value = await probe.bus(look.ctx, ACCOUNTS[0], user_path(look.ctx), ACCOUNTS[1], "Language")
    if value is None:
        return {"absent": f"The account of {look.pc} cannot be read."}
    view = await _locale(look, value, "Like the system")
    # `C` is no language: Ubuntu makes English of it, or leaves what was there, without a word
    view["options"] = [one for one in view["options"] if one["v"] == view["value"] or not one["v"].startswith("C.")]
    return view


async def clock24(look: Look, row, got: list) -> dict:
    return {"value": ok(got)[0]["value"] == "24h"}


async def _ntp(look: Look) -> str | None:
    return await look.once("ntp", lambda: probe.output(look.ctx, ["timedatectl", "show", "-p", "NTP", "--value"]))


async def ntp(look: Look, row, got: list) -> dict:
    if look.shared:
        return {"absent": SERVER_CLOCK}
    out = await _ntp(look)
    return {"value": out.strip() == "yes"} if out else {"absent": "The clock cannot be read."}


async def time_(look: Look, row, got: list) -> dict:
    if look.shared:
        return {"absent": SERVER_CLOCK}
    if (await _ntp(look) or "").strip() == "yes":   # `timedatectl set-time` refuses then, and GNOME greys its row too
        return {"absent": f"{look.pc} sets its clock by itself."}
    return {"value": datetime.datetime.now().strftime("%Y-%m-%dT%H:%M")}


async def timezone(look: Look, row, got: list) -> dict:
    if look.shared:
        return {"absent": SERVER_CLOCK}
    out = await probe.output(look.ctx, ["timedatectl", "show", "-p", "Timezone", "--value"])
    return {"value": out.strip()} if out else {"absent": "The time zone cannot be read."}


async def autotz(look: Look, row, got: list) -> dict:
    return {"absent": SERVER_CLOCK} if look.shared else generic(row, got)


async def autologin(look: Look, row, got: list) -> dict:
    value = await probe.bus(look.ctx, ACCOUNTS[0], user_path(look.ctx), ACCOUNTS[1], "AutomaticLogin")
    return {"value": value} if isinstance(value, bool) else {"absent": "The account cannot be read."}


async def hostname(look: Look, row, got: list) -> dict:
    where = ("org.freedesktop.hostname1", "/org/freedesktop/hostname1", "org.freedesktop.hostname1")
    pretty_, plain = await asyncio.gather(probe.bus(look.ctx, *where, "PrettyHostname"),
                                          probe.bus(look.ctx, *where, "Hostname"))
    return {"value": pretty_ or plain} if pretty_ or plain else {"absent": "The name cannot be read."}


async def sharing(look: Look, row, got: list) -> dict | None:
    service = row.arg
    if service == "rygel":
        state = await probe.unit_enabled(look.ctx, "rygel.service", user=True)
        if state is None or state == "not-found":
            return {"absent": f"Rygel is not installed on {look.pc}."}
        return {"value": state == "enabled"}
    if not probe.installed("grdctl"):
        return {"absent": f"Desktop sharing is not installed on {look.pc}."}
    found, = await gs.batch(look.ctx, [gs.op("read", key(f"{service}:enable"))], look.env)
    if not found["ok"] or (service == "vnc" and look.env.get("XDG_SESSION_TYPE") != "x11"):
        return None                     # VNC is only there on an X11 desktop of an older GNOME
    return {"value": found["value"]}


async def ssh(look: Look, row, got: list) -> dict:
    if look.shared:
        return {"absent": f"Only somebody at {look.pc} could undo this."}
    states = await asyncio.gather(probe.unit_enabled(look.ctx, "ssh.service"),
                                  probe.unit_enabled(look.ctx, "ssh.socket"))
    if not any(states):
        return {"absent": f"SSH is not installed on {look.pc}."}
    return {"value": "enabled" in states}


async def colour(look: Look, row, got: list) -> dict:
    return generic(row, got)


READERS = {"frac": frac, "xwayland": xwayland, "night_pause": night_pause, "brightness": brightness,
           "power_mode": power_mode, "suspend": suspend, "history": history, "housekeeping": housekeeping,
           "report": report, "insights": insights, "connectivity": connectivity, "security": security,
           "forward": forward, "formats": formats, "language": language, "clock24": clock24, "ntp": ntp,
           "time": time_, "timezone": timezone, "autotz": autotz, "autologin": autologin, "hostname": hostname,
           "sharing": sharing, "ssh": ssh, "colour": colour}
