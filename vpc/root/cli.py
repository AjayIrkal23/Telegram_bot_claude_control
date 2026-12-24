"""The command `vpc` at the PC (security.md 7). Everything but the links to the server is the op `admin` of vpc-root.

A PIN is typed without an echo and goes over the socket; a code is only printed. Neither ever stands in an argument
list, where every user of the PC could read it."""
import argparse
import getpass
import json
import os
import pwd
import socket
import subprocess
import sys
import time
from pathlib import Path

if __package__ in (None, ""):               # started as a file: import from the folder that holds vpc/
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from vpc.root import config as settings  # noqa: E402

SOCKET = "/run/vpc/root.sock"
# Runs as the user of the desktop and reads what to show from its standard input
SHOW = """
import sys
from gi.repository import Gio, GLib
app, title, body = sys.stdin.read().split("\\n", 2)
Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(
    "org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications", "Notify",
    GLib.Variant("(susssasa{sv}i)", (app, 0, "", title, body, [], {"urgency": GLib.Variant("y", 2)}, 0)),
    None, Gio.DBusCallFlags.NONE, 5000)
"""


class Refused(Exception):
    pass


def ask(path: str, message: dict, timeout: float = 30) -> dict:
    """One line there, one line back."""
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(timeout)
        conn.connect(path)
        conn.sendall(json.dumps(message).encode() + b"\n")
        with conn.makefile("rb") as answers:
            return json.loads(answers.readline(8 << 20) or b"{}")


def admin(cmd: str, **more):
    path = settings.load().socket if os.environ.get("VPC_TEST") == "1" and os.geteuid() != 0 else SOCKET
    try:
        answer = ask(path, {"id": 1, "op": "admin", "cmd": cmd, **more})
    except PermissionError:
        raise Refused("Only the user of this PC or root may do that.") from None
    except (OSError, ValueError):
        raise Refused("vpc-root does not answer. Look at: systemctl status vpc-root") from None
    if not answer.get("ok"):
        raise Refused(answer.get("msg") or "vpc-root said no.")
    return answer.get("data")


def _user() -> int:
    """The user whose agent runs: from the settings for root, else whoever calls."""
    return settings.load().uid if os.geteuid() == 0 else os.getuid()


def links() -> str:
    """The agent knows them; without it there are none."""
    uid = _user()
    folder = os.environ.get("XDG_RUNTIME_DIR") if uid == os.getuid() else None
    try:
        answer = ask(f"{folder or f'/run/user/{uid}'}/vpc/ctl.sock", {"cmd": "status", "args": {}}, 15)
        return str(int(answer["ok"]["links"]))
    except (OSError, ValueError, KeyError, TypeError):
        return "unknown, vpc-agent does not answer"


def when(moment: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(moment))


def status(args) -> None:
    now = admin("status")
    print(f"{settings.APP}:  " + ("on" if now["on"] else "off (sudo vpc on)"))
    print("PIN:               " + ("set" if now["pin_set"] else "none (sudo vpc pin)"))
    print(f"paired devices:    {now['devices']}")
    print("door for browsers: " + ("open" if now["browser_door"] else "closed"))
    print("links to the server: " + links())


def lock(args) -> None:
    admin("lock_all")
    print("Locked. Programs and terminals go on running.")


def off(args) -> None:
    admin("off")
    print("Off. Nobody reaches this PC through the app until: sudo vpc on")


def on(args) -> None:
    admin("on")
    print("On.")


def pair(args) -> None:
    made = admin("pair")
    code = " ".join(made["code"][i:i + 4] for i in range(0, len(made["code"]), 4))
    print(f"\n    {code}\n\nGood until {when(made['expires'])}, once. The device that gets it may ask for the PIN.")
    if args.screen:
        show("Code to connect a device", f"{code}\nGood for 5 minutes, once.")
    if os.path.exists("/usr/bin/qrencode"):
        subprocess.run(["/usr/bin/qrencode", "-t", "ANSIUTF8"], input=made["code"].encode(), check=False)


def show(title: str, body: str) -> None:
    """A note on the desktop that stays until he closes it. notify-send would show the code to every user of the PC,
    in its argument list, so the text goes in through standard input."""
    user = pwd.getpwuid(_user())
    run = f"/run/user/{user.pw_uid}"
    command = ["/usr/bin/env", "-i", "PATH=/usr/bin", f"HOME={user.pw_dir}", f"XDG_RUNTIME_DIR={run}",
               f"DBUS_SESSION_BUS_ADDRESS=unix:path={run}/bus", "/usr/bin/python3", "-I", "-c", SHOW]
    if os.geteuid() == 0:
        command = ["/usr/sbin/runuser", "-u", user.pw_name, "--", *command]
    text = f"{settings.APP}\n{title}\n{body}".encode()
    done = subprocess.run(command, input=text, stderr=subprocess.DEVNULL, check=False)
    if done.returncode:
        print("It could not be shown on the screen: is somebody logged in there?", file=sys.stderr)


def pin(args) -> None:
    new = getpass.getpass("New PIN (6 to 32 characters): ")
    if getpass.getpass("The same again: ") != new:
        raise Refused("The two are not the same. Nothing was changed.")
    admin("pin", new_pin=new)
    print("The PIN is set. Every device is locked, and every fingerprint has to be set up again.")


def devices(args) -> None:
    found = admin("devices")
    for row in found["rows"]:                   # names come from strangers: repr shows what is in them
        kind = ("Telegram" if row["door"] == "tg" else "browser") + (", phone" if row["phone"] else "")
        print(f"{row['id']}  {row['label']!r}  {kind}  {row['browser'] or ''}  {row['origin']!r}  "
              f"{when(row['last_used'])}")
    print(f"{len(found['rows'])} paired. The door for browsers is {'open' if found['browser_door'] else 'closed'}.")


def remove(args) -> None:
    admin("remove", device=args.id)
    print("Removed. It has to be paired again.")


def log(args) -> None:
    found = admin("log", verify=args.verify)
    if args.verify:
        if not found["ok"]:
            raise Refused(f"The log was changed: it breaks at line {found['broken']} of {found['lines']}.")
        cut = f" {found['cut']} were cut by a power loss." if found["cut"] else ""
        print(f"The log is whole: {found['lines']} lines.{cut}")
        return
    for row in reversed(found["rows"]):
        print(f"{row['seq']:>7}  {when(row['ts'])}  {row['device'] or '-':<16}  {row['ev']:<16} "
              f"{json.dumps(row['detail'])}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vpc", description=f"{settings.APP} on this PC.")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    for name, work, text in (
            ("status", status, "whether it is on, its devices, its door and its links"),
            ("lock", lock, "lock everything on this PC"), ("off", off, "turn it off, until sudo vpc on"),
            ("on", on, "sudo: turn it on again"), ("pair", pair, "sudo: a code that connects one device"),
            ("pin", pin, "sudo: set a new PIN"), ("devices", devices, "sudo: the paired devices"),
            ("remove", remove, "sudo: remove a device"), ("log", log, "sudo: the last lines of the log")):
        command = commands.add_parser(name, help=text)
        command.set_defaults(work=work)
        if name == "pair":
            command.add_argument("--screen", action="store_true", help="also show it on the desktop")
        if name == "remove":
            command.add_argument("id")
        if name == "log":
            command.add_argument("--verify", action="store_true", help="check that nobody changed the log")
    args = parser.parse_args(argv)
    try:
        args.work(args)
    except Refused as error:
        print(error, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
