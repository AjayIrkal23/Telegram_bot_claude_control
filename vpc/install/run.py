"""Carries a plan out (contracts 28.2). Before each step its way back is in the journal; a failure puts back what was
done, in the other order. A removal only goes on. It runs inside the root part."""
import fcntl
import threading
import time
from dataclasses import dataclass, replace

from . import calls_root, fileops, state
from .aptcalls import there
from .checked import LEFT_OUT, checked, note_old_bot, told
from .ctx import AptSaysNo, Ctx, Failed
from .do import LATER, Do

KEPT = "/var/lib/vpc-setup/before/"                 # where the unit of the old bot is kept
NEEDS_NETWORK = ("apt", "venv")
APT, APT_BUSY = ("apt", "apt_gone", "apt_own"), "Another program is installing packages. Waiting until it is done …"
NETWORK_WAIT, NETWORK_LOOK = 600, 10
STOPPED = "Stopped. What was done is put back."
SHUTDOWN = "The PC is shutting down. Start the setup again to go on."
NOT_BACK = "Not put back: {}. The log says why: /var/lib/vpc-setup/setup.log"


@dataclass
class Result:
    ok: bool
    failed: int | None
    error: str
    put_back: bool


def _fill(ctx: Ctx, value):
    """A secret that was not written down (28.2) is asked of the window when its step comes."""
    if isinstance(value, dict):
        return {key: _fill(ctx, one) for key, one in value.items()}
    if isinstance(value, str) and value.startswith(LATER):
        if not ctx.secret:
            raise Failed("Start the setup again: it has to ask for this once more.")
        found = ctx.secret(value.removeprefix(LATER))
        ctx.log.hide(found)
        return found
    return value


def _snapshots(ctx: Ctx, do: Do) -> None:
    """What a `put_back` of this step will need, taken before the step and only the first time."""
    for back in do.back:
        if back.call != "put_back" or back.args.get("from", "undo") != "undo":
            continue
        path, tree = back.args["path"], bool(back.args.get("tree"))
        if ctx.saved(path) is None:
            was = fileops.snapshot(ctx.path(path), tree) if back.root else \
                ctx.user_call("snapshot", {"path": path, "tree": tree})
            ctx.save(path, was)


def _as_user(ctx: Ctx, do: Do, args: dict):
    path = args.get("path", "")
    if do.call in ("swap", "swap_back"):
        args = args | {"old": ctx.old_folder(path), "how": ctx.note(f"swap:{path}"),
                       "pair": ctx.note("swap:/opt/vpc")}          # the environment follows the programs
    elif do.call == "put_back":
        args = args | {"was": ctx.saved(path)}
    result = ctx.user_call(do.call, args, do.timeout or None)
    if do.call == "swap" and (result != "same" or ctx.note(f"swap:{path}") is None):
        ctx.note(f"swap:{path}", result)
    return result


def perform(ctx: Ctx, do: Do, say=lambda line: None) -> None:
    args = told(ctx, do, _fill(ctx, do.args))
    if args is None:
        say(LEFT_OUT)
        return
    _snapshots(ctx, do)
    if do.run:
        ctx.as_user(list(do.run), timeout=do.timeout or None)
    elif do.write:
        path, mode, text = do.write
        if do.root:
            fileops.write(ctx.path(path), text.encode(), mode)
        else:
            ctx.user_call("write", {"path": path, "mode": mode, "text": text})
    elif do.call:
        result = calls_root.call(ctx, do.call, args) if do.root else _as_user(ctx, do, args)
        if do.call == "check":
            checked(ctx, do, result, say, perform)


def _halted(ctx: Ctx) -> bool:
    return ctx.halt is not None and ctx.halt.is_set()


def _apt_held(ctx: Ctx, do: Do) -> bool:
    """Somebody else holds dpkg's lock and the step has work for apt: apt waits without a word
    (DPkg::Lock::Timeout), so the setup says it."""
    if do.call not in APT or do.call == "apt" and all(there(ctx, name) for name in do.args["names"]):
        return False
    try:
        with ctx.path("/var/lib/dpkg/lock-frontend").open("rb+") as lock:
            fcntl.lockf(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)        # closing the file gives it back
    except BlockingIOError:
        return True
    except OSError:
        return False
    return False


def _with_network(ctx: Ctx, do: Do, say, stop: threading.Event) -> None:
    if _apt_held(ctx, do):
        say(APT_BUSY)
    try:
        perform(ctx, do, say)
        return
    except Failed as error:
        if do.call not in NEEDS_NETWORK or isinstance(error, AptSaysNo) or ctx.is_online():
            raise
        ctx.log.line(f"waits for the network, step '{do.say}' failed with: {ctx.log.scrub(str(error))}")
    until = ctx.clock() + NETWORK_WAIT
    say(f"This PC has no network. Waiting until {time.strftime('%H:%M', time.localtime(until))}.")
    while not ctx.is_online() and ctx.clock() < until and not stop.is_set() and not _halted(ctx):
        ctx.sleep(NETWORK_LOOK)
    if _halted(ctx):
        raise Failed(SHUTDOWN)
    perform(ctx, do, say)


def undo(ctx: Ctx, backs: dict, upto: int, say, undone: set = frozenset()) -> bool:
    """The ways back of the steps `upto` to 1. False: one of them did not work. The journal stays then, so that [Finish
    putting back] can try again; a second try that fails ends the run, or this PC would be locked for good (28.2)."""
    ctx.journal.direction("back")
    state.write_state(ctx.root, state="running", direction="back", user=ctx.user)
    says, left = (ctx.journal.read() or {}).get("says", {}), []
    for n in range(upto, 0, -1):
        if n in undone:
            continue
        if left and any(one.args.get("path", "").startswith(KEPT) for one in backs.get(n, ())):
            continue        # a later way back failed, so the kept unit of the old bot may be the only copy there is
        whole = True
        for one in backs.get(n, ()):
            try:
                perform(ctx, one)
            except Exception as error:          # noqa: BLE001 - as much as can be put back is put back
                ctx.log.line(f"putting back step {n}: {error}")
                whole = whole and one.soft      # a word to a service that does not listen leaves nothing behind
        if not whole:           # named as the step: its words alone ("Your old bot runs again") would read as done
            left.append(f"the step '{says.get(n, n)}'")
        elif not left:      # what lies below a failed way back ran while its files were not back: once more
            ctx.journal.undone(n)
        say(n, "back" if whole else "failed", "")
    if not left:
        note_old_bot(ctx)
        ctx.journal.done()
        ctx.forget_undo()
    elif not _halted(ctx):                      # what a shutdown ends is no try
        again = ctx.note("not_back") is not None
        ctx.note("not_back", "; ".join(reversed(left)))
        if again:
            note_old_bot(ctx)
            ctx.journal.done()
    state.write_state(ctx.root, state="back" if not left else "broken" if ctx.journal.open() else "failed")
    return not left


def run(todo: list, say, stop: threading.Event, ctx: Ctx | None = None, kind: str = "new",
        done: set | None = None) -> Result:
    """say(number, state, line): state is running, done, failed or back. `done`: the steps before a power cut."""
    forward, purged = kind != "remove", False
    ctx.old_bot_back = bool(ctx.note("old_bot_back"))       # read by the steps and by the last page
    if done is None:
        ctx.journal.begin(kind, len(todo), ctx.note("facts"))
    for n, do in enumerate(todo, 1):
        if n in (done or ()):
            say(n, "done", "")
            continue
        if _halted(ctx):                                        # a shutdown: the journal stays for [Go on]
            state.write_state(ctx.root, state="broken")
            return Result(False, n, SHUTDOWN, False)
        if stop.is_set() and forward:
            backs = {i: todo[i - 1].back for i in range(1, n)}
            return Result(False, n, STOPPED, undo(ctx, backs, n - 1, say))
        if not purged:
            ctx.journal.before(n, do)
            state.write_state(ctx.root, kind=kind, step=n, of=len(todo), say=do.say, user=ctx.user,
                              state="running" if forward else "removing", direction="on")
        say(n, "running", do.say)
        ctx.log.line(do.show())
        try:
            _with_network(ctx, do, lambda line: say(n, "running", line), stop)
        except Exception as error:              # noqa: BLE001 - whatever broke, it is said and undone
            message = ctx.log.scrub(str(error) or type(error).__name__)
            ctx.log.line(f"step {n}, {do.say}: {message}")
            say(n, "failed", message)
            if do.soft:                         # a server, Telegram or a peer: a note, never a reason
                continue
            if _halted(ctx):                    # ended by the shutdown: nothing is put back now
                state.write_state(ctx.root, state="broken")
                return Result(False, n, SHUTDOWN, False)
            if not forward:
                if not purged:                  # after a purge nothing of ours is written again
                    state.write_state(ctx.root, state="broken")
                return Result(False, n, message, False)
            backs = {i: todo[i - 1].back for i in range(1, n + 1)}
            return Result(False, n, message, undo(ctx, backs, n, say))
        if do.call == "purge":                  # nothing of ours is written again after it
            purged, ctx.log.path = True, None
        if not purged:
            ctx.journal.after(n, True)
        say(n, "done", "")
    if not purged:
        note_old_bot(ctx, removal=kind == "remove")
        ctx.journal.done()
        ctx.forget_undo()
        state.write_state(ctx.root, state="done", step=len(todo))
    return Result(True, None, "", False)


def resume(ctx: Ctx, todo: list, say, stop: threading.Event, back: bool = False) -> Result:
    """[Go on] and [Put everything back] after a power cut; a way back that was begun is only finished."""
    found = ctx.journal.read()
    if found["direction"] == "back" or (back and found["kind"] != "remove"):
        good = undo(ctx, found["back"], found["at"], say, found["undone"])
        ended = not good and not ctx.journal.open()
        return Result(False, None, NOT_BACK.format(ctx.note("not_back")) if ended else "", good)
    return run([replace(one) for one in todo], say, stop, ctx, found["kind"], found["ok"])
