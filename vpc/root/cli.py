"""The command `vpc` at the PC (security.md 7). Everything but what `status` reads beside vpc-root (clilinks.py) is the
op `admin` of vpc-root.

A PIN is typed without an echo and goes over the socket; a code is only printed. Neither ever stands in an argument
list, where every user of the PC could read it."""
import argparse
import getpass
import json
import os
import pwd
import subprocess
import sys
import time
from pathlib import Path

if __package__ in (None, ""):               # started as a file: import from the folder that holds vpc/
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from vpc.root import config as settings  # noqa: E402
from vpc.root.clilinks import Refused, agent_user, ask, broken_setup, dns, front, links  # noqa: E402

SOCKET = "/run/vpc/root.sock"
SETUP = ["/usr/bin/python3", "-I", "-B", "/opt/vpc/install/main.py"]
SETUP_FILE = Path("/etc/vpc/setup.json")
WEB = {"set": "set", "held": 'held since "Not me" (sudo vpc login sets a new one)', "off": "off",
       "none": "not set (sudo vpc login)"}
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


def admin(cmd: str, timeout: float = 30, **more):
    path = settings.load().socket if os.environ.get("VPC_TEST") == "1" and os.geteuid() != 0 else SOCKET
    try:
        answer = ask(path, {"id": 1, "op": "admin", "cmd": cmd, **more}, timeout)
    except PermissionError:
        raise Refused("Only the user of this PC or root may do that.") from None
    except (OSError, ValueError):
        raise Refused("vpc-root does not answer. Look at: systemctl status vpc-root") from None
    if not answer.get("ok"):
        raise Refused(answer.get("msg") or "vpc-root said no.")
    return answer.get("data")


def when(moment: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(moment))


def status(args) -> None:
    if args.front:
        print(front())
        return
    if broken := broken_setup():                # before vpc-root is asked: a broken run can leave it down
        print(broken)
    now = admin("status")
    print(f"{settings.APP}:  " + ("on" if now["on"] else "off (sudo vpc on)"))
    print("PIN:               " + ("set" if now["pin_set"] else "none (sudo vpc pin)"))
    print(f"paired devices:    {now['devices']}")
    print("door for browsers: " + ("open" if now["browser_door"] else "closed"))
    print("web login:         " + WEB.get(now.get("web"), "unknown"))
    print("links to the server: " + links())
    if one := now.get("joining"):               # contracts 27.5: until when it tries, or why it ended
        print("joining:           " + (one.get("error") or f"{one['name']} has not answered yet.")
              + (f" This PC tries until {when(one['until'])}." if one.get("tries") else ""))
    if not broken and (missing := dns()):       # a switch that was cut may still have the test account
        print("Add both lines at your DNS:")
        for line in missing:
            print(f"  {line}")


def login(args) -> None:
    if args.what == "off":
        admin("login_off")
        print("The web login is off. Browsers that came in with the password are signed out.")
        return
    name = input("Name for the web: ")
    password = getpass.getpass("Password: ")
    if getpass.getpass("The same again: ") != password:
        raise Refused("The two are not the same. Nothing was changed.")
    admin("login_set", user=name, password=password)
    print("The web login is set. Browsers that signed in before have to sign in again.")


def bot(args) -> None:
    try:
        alone = json.loads(SETUP_FILE.read_text("utf-8"))["form"] == "bot"
    except (OSError, ValueError, KeyError, TypeError):
        alone = False
    if alone:                                   # no vpc-root there to hand the token to
        raise Refused("This PC has the bot alone. Run: sudo vpc setup --change bot")
    token = getpass.getpass("Token of the bot, from BotFather: ").strip()
    found = admin("bot", token=token, take=args.take, timeout=120)     # Telegram, then the bot starts anew
    print(f"Set. The bot @{found['username']} runs with this token now.")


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
    if not admin("status")["on"]:
        raise Refused("It is off, so a code would be refused. First: sudo vpc on")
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
    user = pwd.getpwuid(agent_user())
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
            raise Refused(f"The log was changed: it breaks at entry {found['broken']}.")
        cut = f" {found['cut']} were cut by a power loss." if found["cut"] else ""
        print(f"The log is whole: {found['lines']} lines.{cut}")
        return
    for row in reversed(found["rows"]):
        print(f"{row['seq']:>7}  {when(row['ts'])}  {row['device'] or '-':<16}  {row['ev']:<16} "
              f"{json.dumps(row['detail'])}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["setup"]:               # before any settings are read: a PC with the bot alone has none (28.2)
        os.execv(SETUP[0], [*SETUP, *argv[1:]])
    parser = argparse.ArgumentParser(prog="vpc", description=f"{settings.APP} on this PC.")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    for name, work, text in (
            ("status", status, "whether it is on, its devices, its door and its links"),
            ("lock", lock, "lock everything on this PC"), ("off", off, "turn it off, until sudo vpc on"),
            ("on", on, "sudo: turn it on again"), ("pair", pair, "sudo: a code that connects one device"),
            ("pin", pin, "sudo: set a new PIN"), ("devices", devices, "sudo: the paired devices"),
            ("remove", remove, "sudo: remove a device"), ("log", log, "sudo: the last lines of the log"),
            ("login", login, "sudo: set the web login; vpc login off switches it off"),
            ("bot", bot, "sudo: enter a new token of the bot, or another bot"),
            ("setup", None, "sudo: set up, change or remove")):
        command = commands.add_parser(name, help=text)
        command.set_defaults(work=work)
        if name == "status":
            command.add_argument("--front", action="store_true", help="what the server takes for a name given by hand")
        if name == "login":
            command.add_argument("what", nargs="?", choices=["off"])
        if name == "bot":
            command.add_argument("--take", action="store_true", help="take it over from the service that has it now")
        if name == "pair":
            command.add_argument("--screen", action="store_true", help="also show it on the desktop")
        if name == "remove":
            command.add_argument("id")
        if name == "log":
            command.add_argument("--verify", action="store_true", help="check that nobody changed the log")
    args = parser.parse_args(argv)
    try:
        args.work(args)
        sys.stdout.flush()
    except BrokenPipeError:                      # `vpc log | head`: nobody reads on
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    except Refused as error:
        print(error, file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):        # also a PIN prompt that was closed
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
