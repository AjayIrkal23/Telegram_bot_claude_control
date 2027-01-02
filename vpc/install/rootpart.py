"""The run itself, as root, in a unit of its own (contracts 28.2). It reads one line: the kind of the run and the
answers. It takes answers, never steps: the plan comes from its own copy of the program."""
import json
import os
import pwd
import signal
import socket
import sys
import threading
import time
from pathlib import Path

if __package__ in (None, ""):               # started as a file: from the source tree, the package or /opt/vpc
    _here = Path(__file__).resolve().parent
    for _top in (_here.parent.parent, _here.parent / "opt", _here.parent):
        if (_top / "vpc" / "common").is_dir() or _top == _here.parent:
            sys.path.insert(0, str(_top))
    __package__ = _here.name
    __import__(__package__)

from . import calls, calls_root, installed, plan, state  # noqa: E402
from .calls_vpc import tell  # noqa: E402
from .ctx import Ctx, Failed  # noqa: E402
from .journal import Journal  # noqa: E402
from .log import Log  # noqa: E402
from .prepare import RUNFILE, Refused, gather, hide, keep_answers, prepare  # noqa: E402
from .run import SHUTDOWN, STOPPED, Result, resume, run  # noqa: E402
from .serve import Running, serve  # noqa: E402

FIELDS = {"kind": str, "user": str, "answers": dict, "front": (dict, type(None)), "staging": bool, "purge": bool,
          "foreground": bool, "ticket": str}
KINDS = (*plan.KINDS, "resume", "check")
SOCKET = "run/vpc-setup/sock"
UPDATES = ("update", "repair", "back")


def parse(line: str) -> dict:
    try:
        msg = json.loads(line)
        if set(msg) - set(FIELDS) or msg["kind"] not in KINDS or not all(
                isinstance(msg[key], kind) for key, kind in FIELDS.items() if key in msg):
            raise ValueError
        if not isinstance(msg["user"], str) or set(msg.get("front") or {}) - {"host", "key"}:
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise Refused("That is not a request of the setup.") from None
    return msg


def _json(path: Path) -> dict:
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def context(root: Path, name: str) -> Ctx:
    """The user of this PC: the one of setup.json when there is one (28.2)."""
    set_up = _json(root / "etc/vpc/setup.json").get("user")
    if set_up and name != set_up:
        raise Refused(f"Docketrun Assist on this PC belongs to {set_up}.")
    try:
        who = pwd.getpwnam(name)
    except KeyError:
        raise Refused(f"There is no user {name} on this PC.") from None
    if who.pw_uid == 0:
        raise Refused("Start it as your own user: docketrun-assist-setup")
    ctx = Ctx(root, who.pw_name, who.pw_uid, who.pw_gid, who.pw_dir)
    ctx.log = Log(state.folder(root) / "setup.log", who.pw_gid)
    ctx.journal = Journal(state.folder(root) / "journal")
    return ctx


def not_done(ctx: Ctx, kind: str, build, error: str, then: str) -> None:
    """`last` in setup.json (28.6). An update that nobody watches also says it in the chat, or it fails in silence. A
    first setup that was put back left no setup.json, and then there is nobody to tell. `then`: the second sentence
    in the chat, `{build}` in it is the installed version."""
    found = _json(ctx.path("/etc/vpc/setup.json"))
    if not found:
        return
    last = {"kind": kind, "build": build, "ok": False, "say": ctx.log.scrub(error), "at": int(time.time())}
    try:
        calls_root.call(ctx, "state", {"set": {"last": last}})
        if kind in UPDATES and error != STOPPED:
            said = last["say"].rstrip(".")
            then = then.format(build=found.get("build"))
            tell(ctx, {"text": f"The update of {found.get('name')} did not work: {said}. {then}"})
    except Exception as failed:                 # noqa: BLE001 - a note: the result itself is what counts
        ctx.log.line(f"telling the result: {failed}")


def _not_done(ctx: Ctx, running: Running, result: Result) -> None:
    if result.ok or result.error in ("", SHUTDOWN):
        return
    then = "Version {build} runs again." if result.put_back else \
        "Open the setup on that PC to finish it." if ctx.journal.open() else "Open the setup on that PC."
    not_done(ctx, running.kind, running.facts.get("build"), result.error, then)


def _bot_line(ctx: Ctx, facts: dict, rows: list) -> str:
    """The end line of a removal (adding-a-pc.md 5), from the facts the run began with: what is found after a break in
    the middle of it is not what was there."""
    def look(argv, timeout=None, **_):
        return ctx.sh(argv, check=False, timeout=timeout)

    try:
        return installed.removed(facts, installed.bot_now(ctx.root, look, ctx.sleep), rows)
    except Failed as error:                     # the removal is done: a line that cannot be made ends nothing
        ctx.log.line(f"the line about the bot: {error}")
        return ""


def carry_out(ctx: Ctx, running: Running, todo: list, say, broken: bool, back: bool) -> Result:
    running.ctx.secret = running.wait_secret
    try:
        if broken:
            result = resume(ctx, todo, say, running.stopped, back)
        else:
            result = run(todo, say, running.stopped, ctx, running.kind)
    except Exception as error:                  # noqa: BLE001 - the window has to hear it
        result = Result(False, None, str(error) or type(error).__name__, False)
    open_ = ctx.journal.open()
    if not open_:
        (state.folder(ctx.root) / RUNFILE).unlink(missing_ok=True)
    _not_done(ctx, running, result)
    nothing_to_undo = running.kind == "remove" or result.error == SHUTDOWN      # a removal only goes on
    if result.ok and running.kind == "remove":
        running.done = _bot_line(ctx, running.facts, running.rows)
    running.end_run(result.ok, result.error, None if nothing_to_undo else result.put_back)
    return result


def watch_shutdown(halt: threading.Event) -> None:
    """A shutdown lets the running step end (28.2). systemd signals every process of the unit, so SIGTERM is held back
    here and, by inheritance, in the programs of a step; SIGKILL after TimeoutStopSec still ends them all."""
    signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM})
    threading.Thread(target=lambda: (signal.sigwait({signal.SIGTERM}), halt.set()), daemon=True).start()


def listen(ctx: Ctx) -> socket.socket:
    path = ctx.path(SOCKET)
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o755)
    path.unlink(missing_ok=True)
    sock = socket.socket(socket.AF_UNIX)
    sock.bind(str(path))
    os.chmod(path, 0o660)
    if os.geteuid() == 0:
        os.chown(path, 0, ctx.gid)
    sock.listen(16)
    return sock


def tell_broken(root: Path = Path("/"), wait=time.sleep) -> int:
    """At a start of the PC with a run that was broken off (contracts 28.6): said once in the chat, the way the setup
    says everything. vpc-setup-boot starts this in a unit of its own, after the network."""
    journal = Journal(state.folder(root) / "journal")
    if not journal.path.is_file() or '"told"' in journal.path.read_text("utf-8", "replace"):
        return 0
    found = _json(root / "etc/vpc/setup.json")
    ctx = context(root, found.get("user") or (state.read_state(root) or {}).get("user") or "")
    for left in range(9, -1, -1):                   # a network that is up does not answer for names at once
        if not journal.open():                      # he may have finished it meanwhile: each try looks again
            return 0
        try:
            tell(ctx, {"text": f"{found.get('name') or 'This PC'}: {state.broken(state.read_state(root) or {})}"})
            break
        except Exception as error:                  # noqa: BLE001 - the next start tries again
            ctx.log.line(f"telling of the broken run: {ctx.log.scrub(str(error))}")
            if not left:
                return 1
            wait(60)
    journal.told()
    return 0


def main(stdin=None, stdout=None, root: Path = Path("/"), program: Path | None = None, setup=None) -> int:
    """`setup(ctx)`: a test puts its stand-ins in here."""
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout

    def told(**line) -> None:
        print(json.dumps(line), file=stdout, flush=True)

    held = None
    try:
        msg = parse(stdin.readline())
        ctx = context(Path(root), msg["user"])
        if setup:
            setup(ctx)
        hide(ctx, msg)
        held = state.lock(ctx.root)
        held.__enter__()
        program = (program or Path(__file__).resolve().parents[1]).resolve()
        open_ = ctx.journal.open()
        if msg["kind"] == "remove" and open_ and open_["kind"] == "remove":     # `apt remove` once more goes on
            msg = msg | {"kind": "resume"}
        broken = msg["kind"] == "resume"
        back = broken and bool((msg.get("answers") or {}).get("back"))
        if msg["kind"] == "check":
            kind, facts, answers, todo = "check", gather(ctx, program), msg.get("answers") or {}, []
        else:
            kind, facts, answers, todo = prepare(ctx, msg, program)
            if not broken:
                keep_answers(ctx, msg)
    except (Refused, state.Busy, plan.Damaged, calls.Refused, ValueError, OSError) as error:
        told(ok=False, msg=str(error))
        return 2
    running = Running(kind, ctx, facts, answers, todo, ticket=msg.get("ticket", ""))
    ctx.halt = threading.Event()
    foreground = msg.get("foreground", False)
    sock = None if foreground else listen(ctx)
    told(ok=True)
    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        watch_shutdown(ctx.halt)

    def say(n: int, state_: str, line: str) -> None:
        running.say(n, state_, line)
        if foreground and line:
            print(ctx.log.scrub(line), file=stdout, flush=True)

    if not foreground and stdout is sys.stdout:     # from here on nobody has to read: a lost window ends nothing
        nowhere = os.open(os.devnull, os.O_WRONLY)
        os.dup2(nowhere, sys.stdout.fileno())
    server = None
    if sock:
        server = threading.Thread(target=serve, args=(running, sock), daemon=True)
        server.start()
    try:
        result = Result(True, None, "", False) if kind == "check" else \
            carry_out(ctx, running, todo, say, broken, back)
        if kind == "check":
            running.end_run(True, "")
    finally:
        held.__exit__(None, None, None)
    if foreground and not result.ok:
        print(result.error, file=stdout, flush=True)
    elif foreground and running.done:           # `apt remove`: there is no window
        print(running.done, file=stdout, flush=True)
    if server:
        while server.is_alive() and not ctx.halt.is_set():
            server.join(1)
        sock.close()
        ctx.path(SOCKET).unlink(missing_ok=True)
    return 0 if result.ok else 3 if running.stopped.is_set() else 1


if __name__ == "__main__":
    sys.exit(tell_broken() if sys.argv[1:] == ["--broken"] else main())
