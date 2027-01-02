"""The program that he starts (contracts 28.2): `docketrun-assist-setup`, or `sudo vpc setup …`. It runs as him, asks in
a page or in the terminal, and starts the root part for what changes this PC. Exit codes: 0 done, 1 a step failed and
was put back, 2 not possible on this PC, 3 stopped by him."""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

if __package__ in (None, ""):               # started as a file: from the source tree, the package or /opt/vpc
    _here = Path(__file__).resolve().parent
    for _top in (_here.parent.parent, _here.parent / "opt", _here.parent):
        if (_top / "vpc" / "common").is_dir() or _top == _here.parent:
            sys.path.insert(0, str(_top))
    __package__ = _here.name
    __import__(__package__)

from . import facts, plan, remote, second, telegram, text, unattended, web  # noqa: E402
from .answering import NOTHING, Refused  # noqa: E402
from .session import App  # noqa: E402
from .setup import Setup  # noqa: E402
from .terminal import Back, Terminal  # noqa: E402

CHANGE = ("name", "address", "server", "join", "bot", "shared")
ALONE = ("update", "resume", "repair", "golive", "remove", "back", "bot-back")
OLDER_MAY = ("remove", "back", "bot-back")       # what an older program may still do to a newer installation
NEEDS_ONE = ("update", "repair", "golive", "back", "bot-back", *(f"change:{one}" for one in CHANGE))
NOT_SET_UP = "Docketrun Assist is not set up on this PC. To set it up: docketrun-assist-setup"


def arguments(argv) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="docketrun-assist-setup", description="Set up Docketrun Assist on this PC.",
                                     allow_abbrev=False)
    parser.add_argument("--text", action="store_true", help="ask in the terminal")
    parser.add_argument("--dry-run", action="store_true", help="print every step and change nothing")
    parser.add_argument("--answers", metavar="FILE", help="ask nothing; the file has to be for you alone (0600)")
    parser.add_argument("--staging", action="store_true", help="the test certificate, and the bot stays as it is")
    one = parser.add_mutually_exclusive_group()
    one.add_argument("--change", choices=CHANGE)
    for kind in ALONE:
        one.add_argument(f"--{kind}", action="store_true")
    parser.add_argument("--purge", action="store_true", help="with --remove: forget the address, PIN and log too")
    found = parser.parse_args(argv)
    if found.purge and not found.remove:
        parser.error("--purge goes with --remove")
    found.kind = f"change:{found.change}" if found.change else \
        next((kind for kind in ALONE if getattr(found, kind.replace("-", "_"))), "")
    return found


def answers_file(path: str) -> dict:
    """It holds the token and the PIN, so nobody else may read it."""
    try:
        with open(path, encoding="utf-8") as file:
            found = os.fstat(file.fileno())
            if found.st_mode & 0o077 or found.st_uid not in (os.getuid(), 0):
                raise Refused(f"{path} can be read by others. First: chmod 600 {path}")
            data = json.load(file)
    except (OSError, UnicodeError):
        raise Refused(f"{path} cannot be read.") from None
    except ValueError:
        raise Refused(f"{path} is not JSON.") from None
    if not isinstance(data, dict):
        raise Refused(f"{path} holds no answers.")
    return data


def _older(release, found: dict) -> bool:
    def number(build) -> tuple:
        return tuple(int(part) for part in str(build or "").replace(".", "-").split("-") if part.isdigit())
    installed = found.get("installed") or {}
    return number(installed.get("build")) > number(release.build)


def _anyway(said: str) -> bool:
    """28.6: an older build asks first."""
    try:
        return Terminal().yes(f"{said}\nUse the older version anyway?")
    except (EOFError, Back):
        return False


def _window(args, env) -> bool:
    """Whether the questions go into a page: not as root, over ssh, without a desktop or without a browser."""
    return not args.text and os.getuid() != 0 and not env.get("SSH_CONNECTION") \
        and bool(env.get("DISPLAY") or env.get("WAYLAND_DISPLAY")) and bool(shutil.which("xdg-open"))


def _page_there(setup, env) -> int | None:
    """A second start shows the window that is there; None when this one is to be it."""
    said = second.find(setup.release.build)
    if not said or said.get("quit"):
        return None
    if said.get("refused"):
        print(said["refused"])
        return 2
    app = App(setup, Path.home(), setup.release.build)
    web.browser(app.write_small(str(said["url"])))
    return 0


def main(argv=None, env=os.environ, make=Setup, program: Path | None = None) -> int:
    args = arguments(argv)
    setup = None
    try:
        release = plan.release(program or Path(__file__).resolve().parents[1])
        if os.getuid() == 0 and facts.refusal_of_root():
            print(facts.refusal_of_root())
            return 2
        setup = make(release, staging=args.staging)
        tty = sys.stdin is not None and sys.stdin.isatty()
        if args.kind not in OLDER_MAY and _older(release, setup.facts):
            said = f"Version {release.build} is older than the installed one. To go back: sudo vpc setup --back."
            if args.answers or args.dry_run or not tty:
                print(said)
                if args.kind == "update" and not args.dry_run:      # nobody watches an update (28.6)
                    unattended.refused(setup, said)
                return 2
            if not _anyway(said):
                print(NOTHING)
                return 3
            if not args.kind and not setup.facts.get("run"):
                args.kind = "update"                    # the menu of an older program offers no update
        if args.kind in NEEDS_ONE and not (setup.facts.get("installed") or setup.facts.get("run")):
            print(NOT_SET_UP)
            return 2
        given = answers_file(args.answers) if args.answers else None
        if args.dry_run:
            return unattended.dry_run(setup, args.kind, given or {}, args.purge)
        if given is not None or (args.kind == "update" and not tty):
            return unattended.run(setup, args.kind, given or {}, args.purge)
        window = _window(args, env)
        if window and (there := _page_there(setup, env)) is not None:
            return there
        if args.kind:
            setup.choose(args.kind, args.purge)
        if window:
            return web.serve(setup)
        if not tty:
            print("Start it in a terminal, or at the desktop of this PC: docketrun-assist-setup")
            return 2
        if not args.text:
            print("No browser here, so the questions are asked in this terminal.")
        return text.ask(setup)
    except plan.Damaged as error:
        print(error)
    except (Refused, remote.Refused, telegram.Refused) as error:
        print(*filter(None, (str(error), setup.webhook_gone() if setup else "")), sep="\n")
    except KeyboardInterrupt:
        last, code = setup.parting() if setup else (NOTHING, 3)
        print(f"\n{last}")
        return code
    return 2


if __name__ == "__main__":
    sys.exit(main())
