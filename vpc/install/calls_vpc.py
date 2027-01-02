"""The calls of root that know what this app is: the release, the PIN, vpc-root, what stays after a removal."""
import json
from pathlib import Path

from . import debfile, fileops, releasefile, state
from .ctx import Ctx, Failed

PIN = "/var/lib/vpc/pin.json"
DATA = ("/var/lib/vpc", "/var/log/vpc", "{home}/.local/state/vpc", "{home}/.local/state/claude-rc-bot",
        "/var/lib/vpc-setup")


def _json(path: Path) -> dict:
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def stage(ctx: Ctx, args: dict) -> None:
    """The release of this run, copied where nobody can change it and checked there: all later steps read only it."""
    source = releasefile.release(ctx.path(args["from"]))
    dest = state.folder(ctx.root) / f"release-{source.build}"
    if source.root.resolve() != dest.resolve():
        new = dest.with_name(dest.name + ".new")
        fileops.gone(new)
        fileops.folder(new, 0o755)
        for rel in [*source.files, "release.json"]:
            path = source.root / rel if rel == "release.json" else source.path(rel)
            below = new if rel == "release.json" or rel.startswith(releasefile.BESIDE) else new / "opt"
            fileops.copy_tree(path, below / rel)
        if (source.root / "deb").is_dir():
            fileops.copy_tree(source.root / "deb", new / "deb")
        releasefile.release(new)
        fileops.gone(dest)
        new.rename(dest)
    installed = _json(ctx.path("/etc/vpc/setup.json")).get("build")
    for other in dest.parent.glob("release-*"):
        if other.name not in (dest.name, f"release-{installed}"):
            fileops.gone(other)


def releases_gone(ctx: Ctx, args: dict) -> None:
    """The copies of the program that runs made. A removal without purge keeps the rest of their folder (28.6)."""
    for one in state.folder(ctx.root).glob("release-*"):
        fileops.gone(one)


def deb(ctx: Ctx, args: dict) -> None:
    """The file for the next PC. A release without deb/ (a repair from /opt/vpc) keeps the one that is there."""
    source, to = ctx.path(args["from"]), ctx.path(args["to"])
    if (source / "deb").is_dir():
        debfile.build(source, to, ctx.runner)
        return
    old = ctx.path("/opt/vpc/release") / to.name
    if old.is_file():
        fileops.write(to, old.read_bytes(), 0o644)


def pin(ctx: Ctx, args: dict) -> None:
    """Written by the functions that `vpc pin` uses. A PC that has one keeps it; the old bot's is taken over."""
    from vpc.root import store
    from vpc.root.auth import pin as pins
    target = ctx.path(PIN)
    old = ctx.path(f"{ctx.home}/.config/claude-rc-bot/pin.json")
    if old.is_file() and not old.is_symlink():
        entry = _json(old)
        if pins.whole(entry):
            store.write(target, json.dumps(entry).encode())
            old.unlink()
            return
    if not target.is_file() and args.get("pin"):
        store.write(target, json.dumps(pins.make(pins.rules(args["pin"]))).encode())


def admin(ctx: Ctx, args: dict):
    message = dict(args["args"])
    if "code_of" in message:                        # the mark that /opt/vpc will have (27.6)
        from vpc.common.code_hash import code_hash
        message["code"] = code_hash(ctx.path(message.pop("code_of")))
    if ctx.ask:
        ask = ctx.ask
    else:
        from vpc.root.cli import ask
    for left in range(9, -1, -1):                   # a service that has just been started answers a moment later
        try:
            answer = ask(str(ctx.path("/run/vpc/root.sock")), {"id": 1, "op": "admin", "cmd": args["cmd"], **message})
            break
        except (OSError, ValueError):
            if not left:
                raise Failed("vpc-root does not answer.") from None
            ctx.sleep(1)
    if not answer.get("ok"):
        raise Failed(ctx.log.scrub(answer.get("msg") or "vpc-root said no."))
    return answer.get("data")


def tell(ctx: Ctx, args: dict) -> None:
    """The result, in the chat of the owner (28.6, `last`)."""
    from . import telegram
    values = fileops.env_read(ctx.path(f"{ctx.home}/.config/claude-rc-bot/bot.env"))
    owners = _json(ctx.path("/etc/vpc/root.json")).get("owner_ids") or values.get("ALLOWED_USER_IDS", "").split(",")
    token = values.get("TELEGRAM_BOT_TOKEN", "").strip("\"'")
    if token and owners and str(owners[0]).strip().isdigit():
        ctx.log.hide(token)
        telegram.say(token, int(owners[0]), args["text"])


def kept(ctx: Ctx, args: dict) -> None:
    """What the next setup on this PC needs, and the list of what `apt purge` deletes."""
    agent = _json(ctx.path(f"{ctx.home}/.config/vpc/agent.json"))
    root = _json(ctx.path("/etc/vpc/root.json"))
    front = agent.get("front") or {}
    key = ctx.path("/var/lib/vpc/root_key.pem")
    name = agent.get("pc") or root.get("pc") or _json(ctx.path("/etc/vpc/setup.json")).get("name") or ""
    found = {"host": agent.get("host"), "front_key": front.get("key"), "name": name,
             "root_key": key.read_text() if key.is_file() else None,
             "letter": next((c.upper() for c in name if c.isalnum()), ""),
             "peers": _json(ctx.path("/var/lib/vpc/peers.json")), "server": root.get("server"),
             "wake_mac": agent.get("wake_mac")}
    folder = state.folder(ctx.root)
    folder.mkdir(parents=True, exist_ok=True, mode=0o755)
    if found["host"]:
        fileops.write(folder / "kept.json", json.dumps(found).encode(), 0o600)
        state.write_state(ctx.root, kept={"host": found["host"], "name": name, "pin": ctx.path(PIN).is_file(),
                                          "login": ctx.path("/var/lib/vpc/login.json").is_file()})
    paths = [one.replace("{home}", ctx.home) for one in DATA]
    if _json(ctx.path("/etc/vpc/page.json")).get("caa"):        # said now: /etc/vpc is gone at a later `apt purge`
        paths.insert(0, f"keep:{ctx.home}/.local/state/vpc/certs")
    # one path to a line: the postrm of the package reads it with sed
    fileops.write(folder / "purge.json", (json.dumps(paths, indent=0, ensure_ascii=False) + "\n").encode(), 0o600)


def purge(ctx: Ctx, args: dict) -> None:
    """Everything that a removal keeps otherwise. The certificates stay when a CAA entry names their account."""
    certs, held = ctx.path(f"{ctx.home}/.local/state/vpc/certs"), None
    if certs.is_dir() and _json(ctx.path("/etc/vpc/page.json")).get("caa"):
        keep = ctx.path(f"{ctx.home}/docketrun-assist-acme")
        ctx.as_user(["mv", str(certs), str(keep)], check=False)
        if certs.is_dir():                      # the account must not be lost, whatever stopped the move
            held = certs.parent
            ctx.log.line("The certificates could not be moved, so they stay in ~/.local/state/vpc/certs: the CAA "
                         "entry of your DNS names their account.")
        else:
            ctx.log.line("The certificates stay in ~/docketrun-assist-acme: the CAA entry of your DNS names their "
                         "account. A new setup with the same address uses them again; else remove the entry.")
    logs = ctx.path("/var/log/vpc")
    if logs.is_dir():
        ctx.sh(["chattr", "-R", "-a", str(logs)], check=False)
    for one in DATA:
        path = ctx.path(one.replace("{home}", ctx.home))
        if path != held:
            fileops.gone(path)
