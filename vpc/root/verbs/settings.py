"""sys.*: login, clock, name, SSH, automatic updates, problem reports, the look for the internet."""
import os
import re
from datetime import datetime

from vpc.common.protect_rules import SSH
from vpc.common.protocol import VpcError

from .common import out, plain, turn, write

PERIODIC = "/etc/apt/apt.conf.d/20auto-upgrades"
EFFECTIVE = ["apt-config", "dump", "APT::Periodic::Unattended-Upgrade"]
UPGRADER = "/usr/bin/unattended-upgrade"
ACCOUNTS = "org.freedesktop.Accounts"
NM = ["org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager", "org.freedesktop.NetworkManager"]
WHOOPSIE = ["com.ubuntu.WhoopsiePreferences", "/com/ubuntu/WhoopsiePreferences", "com.ubuntu.WhoopsiePreferences"]
BEHIND, AHEAD = 50, 600                 # seconds: contracts 7 takes Telegram's data 60 s early and, to pair, 1 h late


def _only_at_the_pc(rctx) -> None:
    if rctx.config.shared:
        raise VpcError("refused", SSH.replace("{pc}", rctx.config.pc))


def _word(on: bool) -> str:
    return "true" if on else "false"


async def autologin(rctx, args: dict, secret: dict) -> None:
    await out(rctx, ["busctl", "call", ACCOUNTS, f"/org/freedesktop/Accounts/User{rctx.config.uid}", f"{ACCOUNTS}.User",
                     "SetAutomaticLogin", "b", _word(args["on"])])


async def ntp(rctx, args: dict, secret: dict) -> None:
    _only_at_the_pc(rctx)
    await out(rctx, ["timedatectl", "set-ntp", _word(args["on"])])


async def time(rctx, args: dict, secret: dict) -> None:
    """The phone's own clock stands in the seal of this action. A PC whose clock is far from it takes Telegram's proof
    of who he is for old or for one of the future, and he would not get in again."""
    _only_at_the_pc(rctx)
    try:
        if not re.fullmatch(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(:\d\d)?([+-]\d\d:\d\d)?", args["iso"]):
            raise ValueError
        moment = datetime.fromisoformat(args["iso"])
        new = moment.timestamp()                        # without a zone it is the time of this PC
    except (ValueError, OverflowError, OSError):
        raise VpcError("bad_args", "A date and a time as 2026-12-23T10:00:00.") from None
    if not rctx.seal:
        raise VpcError("need_pin", "The PIN is needed for this.")
    phone = rctx.seal.data["n"] / 1000
    if not phone - BEHIND <= new <= phone + AHEAD:
        raise VpcError("refused", "That is too far from the clock of your phone. This app could not get in any more.")
    await out(rctx, ["timedatectl", "set-time", "--", datetime.fromtimestamp(new).strftime("%Y-%m-%d %H:%M:%S")])
    rctx.core.trust_clock()                             # else a clock that went back makes his next login look old


async def timezone(rctx, args: dict, secret: dict) -> None:
    _only_at_the_pc(rctx)
    if args["zone"] not in (await out(rctx, ["timedatectl", "list-timezones"])).split("\n") or not args["zone"]:
        raise VpcError("bad_args", "This PC does not know that time zone.")
    await out(rctx, ["timedatectl", "set-timezone", "--", args["zone"]])


async def hostname(rctx, args: dict, secret: dict) -> None:
    """Only the shown name: programs and the network go on using the other one."""
    await out(rctx, ["hostnamectl", "set-hostname", "--pretty", "--", plain(args["pretty"], "The name", 64)])


async def ssh(rctx, args: dict, secret: dict) -> None:
    _only_at_the_pc(rctx)
    text = await out(rctx, ["systemctl", "show", "-p", "Id,LoadState,Conflicts", "--", "ssh.service", "ssh.socket"])
    units = {}
    for block in text.split("\n\n"):
        facts = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        if facts.get("LoadState") not in (None, "not-found"):
            units[facts["Id"]] = facts.get("Conflicts", "").split()
    if "ssh.service" not in units:
        raise VpcError("not_supported", f"{rctx.config.pc} has no SSH server.")
    if args["on"] and "ssh.service" in units.get("ssh.socket", []):     # Ubuntu 22.04: one or the other
        del units["ssh.socket"]
    await out(rctx, ["systemctl", "enable" if args["on"] else "disable", "--now", "--", *sorted(units)], line=0)


async def auto_updates(rctx, args: dict, secret: dict) -> None:
    """Off stops the installing only: the lists are fetched as before, so the page Updates stays right."""
    if args["on"] and not os.path.exists(UPGRADER):
        raise VpcError("not_supported", f"{rctx.config.pc} has no program for automatic updates.")
    wanted = {"Update-Package-Lists": "1", "Unattended-Upgrade": "1"} if args["on"] else {"Unattended-Upgrade": "0"}
    async with turn(rctx, "updates"):
        await write(rctx, PERIODIC, _periodic(wanted).encode("utf-8", "surrogateescape"))
        # apt reads many files and takes the last word: another one may decide this
        found = re.search(r'Unattended-Upgrade "([^"]*)"', await out(rctx, EFFECTIVE))
    if found and found[1] != wanted["Unattended-Upgrade"]:
        raise VpcError("failed", f"Automatic updates are still {'off' if args['on'] else 'on'}: apt takes that setting "
                                 "from another place in /etc/apt/apt.conf.d.")


def _periodic(wanted: dict[str, str]) -> str:
    """The file as it is, with these values in it."""
    try:
        with open(PERIODIC, encoding="utf-8", errors="surrogateescape") as file:
            text = file.read()
    except FileNotFoundError:
        text = ""
    if text and not text.endswith("\n"):
        text += "\n"                        # else an added line could become part of a note on the last one
    for key, value in wanted.items():
        line = f'APT::Periodic::{key} "{value}";'
        text, there = re.subn(rf'^[ \t]*APT::Periodic::{key}\s+"[^"]*";', line, text, flags=re.M)
        if not there:
            text += f"{line}\n"
    return text


async def report_problems(rctx, args: dict, secret: dict) -> None:
    """The step that sends less comes first, so that a failure in between never sends more than he wanted."""
    calls = {"never": [("SetAutomaticallyReportCrashes", False), ("SetReportCrashes", False)],
             "ask": [("SetAutomaticallyReportCrashes", False), ("SetReportCrashes", True)],
             "auto": [("SetReportCrashes", True), ("SetAutomaticallyReportCrashes", True)]}[args["value"]]
    for method, on in calls:
        await out(rctx, ["busctl", "call", *WHOOPSIE, method, "b", _word(on)])


async def connectivity_check(rctx, args: dict, secret: dict) -> None:
    await out(rctx, ["busctl", "set-property", *NM, "ConnectivityCheckEnabled", "b", _word(args["on"])])
