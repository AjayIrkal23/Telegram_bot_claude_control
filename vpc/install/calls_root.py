"""The calls of root (contracts 30.4): files, units and services. Those of the release, the PIN, vpc-root and the
removal are in calls_vpc.py. Each may be done twice without harm."""
import json
import tempfile
from pathlib import Path

from . import fileops, state
from .aptcalls import apt, apt_gone, apt_own  # noqa: F401 - names of calls.py
from .calls_vpc import admin, deb, kept, pin, purge, releases_gone, stage, tell  # noqa: F401 - names of calls.py
from .ctx import Ctx, Failed

SYSTEMD = "/etc/systemd/system/"
SETUP = "/etc/vpc/setup.json"
BEFORE = "before"
# where his work runs on after he signs out: the bot's Claude sessions, the app's terminals and his own tmux
TMUX = (["tmux", "-L", "claude-rc"], ["tmux", "-L", "vpc-term"], ["tmux"])


def folder(ctx: Ctx, args: dict) -> None:
    path = ctx.path(args["path"])
    fileops.folder(path, args["mode"])
    if args["owner"] == "user":
        ctx.chown(path, ctx.uid, ctx.gid)


def tree(ctx: Ctx, args: dict) -> None:
    source, to = ctx.path(args["from"]), ctx.path(args["to"])
    if not args.get("keep_assets"):
        fileops.copy_tree(source, to)
        return
    # the hashed files of the page before, so that one that is open still finds its parts (28.6)
    told = ctx.path(args["keep_assets"])
    files = json.loads(told.read_text("utf-8"))["files"] if told.is_file() else {}
    for rel in files:
        if rel.startswith("web/assets/") and ".." not in rel:
            old, new = source / rel[4:], to / rel[4:]
            if old.is_file() and not new.exists():
                fileops.copy_tree(old, new)


def swap(ctx: Ctx, args: dict) -> str:
    path, old = ctx.path(args["path"]), ctx.old_folder(args["path"])
    how = fileops.swap_before(path, old) if args.get("with") == "before" else fileops.swap(path, old)
    if how != "same" or ctx.note(f"swap:{args['path']}") is None:
        ctx.note(f"swap:{args['path']}", how)
    return how


def swap_back(ctx: Ctx, args: dict) -> None:
    how = ctx.note(f"swap:{args['path']}") or ("swapped" if args.get("with") == "before" else None)
    fileops.swap_back(ctx.path(args["path"]), how, ctx.old_folder(args["path"]))


def boot_mark(ctx: Ctx, args: dict) -> None:
    """Which folder is which before the exchange, so that vpc-setup-boot can tell whether it happened."""
    def number(path: Path):
        return path.stat().st_ino if path.is_dir() else None

    pairs = []
    for path in args.get("pairs") or ():
        # --back trades with .before, everything else with .new
        beside = ".new" if ctx.path(path + ".new").is_dir() else ".before"
        pairs.append({"file": str(ctx.path(path)), "from": beside, "new": number(ctx.path(path + beside)),
                      "old": number(ctx.path(path))})
    ctx.journal.mark(args["at"], pairs)


def state_(ctx: Ctx, args: dict) -> None:
    path = ctx.path(SETUP)
    data = json.loads(path.read_text()) if path.is_file() else {}
    fileops.write(path, (json.dumps(data | args["set"], indent=1) + "\n").encode(), 0o644)


def settings(ctx: Ctx, args: dict) -> None:
    set_ = dict(args["set"])
    if args.get("bot_id_from"):
        token = fileops.env_read(ctx.path(args["bot_id_from"])).get("TELEGRAM_BOT_TOKEN", "")
        number = token.strip("\"'").split(":")[0]
        if number.isdigit():
            set_["bot_ids"] = [int(number)]
    source = ctx.path(args["from"]) if args.get("from") else None
    if args.get("copy"):                        # these keys follow the other file, also when they are there already
        told = fileops.env_read(source)
        set_ |= {key: told[key] for key in args["copy"] if key in told}
        source = None
    fileops.settings(ctx.path(args["path"]), args["mode"], set_, args["add"], source, args.get("only"),
                     tuple(args.get("drop") or ()), args.get("also"))


def _reload(ctx: Ctx) -> None:
    ctx.sh(["systemctl", "daemon-reload"])


def verify_unit(ctx: Ctx, name: str, text: str, user: bool = False) -> None:
    """systemd reads the filled-in unit before it is put in place; it changes nothing."""
    with tempfile.TemporaryDirectory() as folder_:
        Path(folder_, name).write_text(text)
        if user:
            Path(folder_).chmod(0o755)
            Path(folder_, name).chmod(0o644)
            done = ctx.as_user(["systemd-analyze", "--user", "verify", f"{folder_}/{name}"], check=False)
        else:
            done = ctx.sh(["systemd-analyze", "verify", f"{folder_}/{name}"], check=False)
    if done.returncode:
        said = (done.stderr or "").strip().splitlines()
        raise Failed(f"The unit {name} is not right: {said[-1] if said else 'systemd refused it'}.")


def unit(ctx: Ctx, args: dict) -> None:
    verify_unit(ctx, args["name"], args["text"])
    fileops.write(ctx.path(SYSTEMD + args["name"]), args["text"].encode(), 0o644)
    _reload(ctx)


def unit_off(ctx: Ctx, args: dict) -> None:
    if args["name"] == "claude-rc-bot.service" and not ours(ctx, "claude-rc-bot"):
        return                                          # a bot that this program did not set up is never touched
    ctx.sh(["systemctl", "disable", "--now", args["name"]], check=False)
    ctx.path(SYSTEMD + args["name"]).unlink(missing_ok=True)
    _reload(ctx)


def ours(ctx: Ctx, name: str) -> bool:
    """Whether the unit of this name is one that runs from /opt/vpc, not the bot of before."""
    path = ctx.path(f"{SYSTEMD}{name}.service")
    return path.is_file() and "/opt/vpc" in path.read_text("utf-8", "replace")


def service(ctx: Ctx, args: dict) -> None:
    name, do = args["name"], args["do"]
    if do == "none" or (args.get("ours") and not ours(ctx, name)):
        return
    if do == "daemon-reload":
        _reload(ctx)
    elif do == "end_terminals":
        ctx.sh(["tmux", "-S", str(ctx.path("/run/vpc/term.sock")), "kill-server"], check=False)
    elif do in ("stop", "disable"):
        ctx.sh(["systemctl", do, name], check=False, timeout=130)        # one that is not there is stopped
    else:
        ctx.sh(["systemctl", do, name], timeout=130)
    if args.get("settle"):
        ctx.sleep(args["settle"])


def keep(ctx: Ctx, args: dict) -> None:
    """The bot's unit of before: once, and never one that runs /opt/vpc already."""
    source = ctx.path(args["path"])
    to = state.folder(ctx.root) / BEFORE / source.name
    if source.is_file() and not to.exists() and "/opt/vpc" not in source.read_text("utf-8", "replace"):
        to.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fileops.write(to, source.read_bytes(), 0o600)


def put_back(ctx: Ctx, args: dict) -> None:
    path = ctx.path(args["path"])
    if args.get("from") == BEFORE:
        source = state.folder(ctx.root) / BEFORE / path.name
        # a unit that is there and is not ours was written since: it stays
        if not source.is_file() or (path.is_file() and "/opt/vpc" not in path.read_text("utf-8", "replace")):
            return
        fileops.write(path, source.read_bytes(), 0o644)
    else:
        was = ctx.saved(args["path"])
        if was is None:
            return
        if args["path"].startswith("/var/log/") and was["kind"] == "none" and path.is_dir():
            ctx.sh(["chattr", "-R", "-a", str(path)], check=False)
        fileops.restore(path, was)
    if args["path"].startswith(SYSTEMD):
        _reload(ctx)


def linger(ctx: Ctx, args: dict) -> None:
    if args["on"]:
        ctx.sh(["loginctl", "enable-linger", ctx.user])
        bus = ctx.path(f"/run/user/{ctx.uid}/bus")      # his services start behind our back; the next step talks to them
        for _ in range(150):
            if bus.exists():
                return
            ctx.sleep(0.2)
    elif any(ctx.as_user([*server, "ls"], check=False).returncode == 0 for server in TMUX):
        ctx.log.line("Claude sessions or tmux of yours run, so your services stay after you sign out (linger).")
    else:
        ctx.sh(["loginctl", "disable-linger", ctx.user], check=False)


def gone(ctx: Ctx, args: dict) -> None:
    path = ctx.path(args["path"])
    if args.get("empty"):                       # a folder that holds something stays
        if path.is_dir() and not any(path.iterdir()):
            path.rmdir()
        return
    if args["path"].startswith("/var/log/") and path.exists():
        ctx.sh(["chattr", "-R", "-a", str(path)], check=False)
    fileops.gone(path)


def call(ctx: Ctx, name: str, args: dict):
    """The step `name` of calls.ROOT."""
    return {"state": state_}.get(name, globals().get(name))(ctx, args)
